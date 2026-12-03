/** 液态玻璃分段导航。使用浏览器布局测量胶囊位置，页面访问与面板生命周期由调用者管理。 */
import React, { useLayoutEffect, useRef } from "react";

/** 渲染 items 中的可用标签；点击或按方向键时把标签 id 传给 onSelect。 */
export function GlassTabs({ id, label, items, value, onSelect, variant }) {
  const list = useRef(null);

  useLayoutEffect(() => {
    const container = list.current;
    const buttons = Array.from(container.querySelectorAll('[role="tab"]'));
    const active = buttons.find((button) => button.getAttribute("aria-selected") === "true");
    function updateThumb() {
      if (!active?.offsetWidth) return;
      container.style.setProperty("--thumb-offset", active.offsetLeft + "px");
      container.style.setProperty("--thumb-width", active.offsetWidth + "px");
    }
    updateThumb();
    // 字体加载和标签文字变化都可能改变前面标签的宽度。
    const observer = new ResizeObserver(updateThumb);
    observer.observe(container);
    buttons.forEach((button) => observer.observe(button));
    return () => observer.disconnect();
  }, [items, value]);

  function handleKeys(event) {
    const buttons = Array.from(list.current.querySelectorAll('[role="tab"]'));
    const index = buttons.indexOf(event.target);
    const direction = event.key === "ArrowLeft" ? -1 : 1;
    if (index < 0 || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    const next = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1
      : (index + direction + buttons.length) % buttons.length;
    event.preventDefault();
    buttons[next].focus();
    onSelect(items[next].id);
  }

  return <div className={`glass-tabs ${variant}`} role="tablist" aria-label={label} ref={list} onKeyDown={handleKeys}>
    <span className="glass-tab-thumb" aria-hidden="true" />
    {items.map((item) => <button key={item.id} id={`${id}-tab-${item.id}`} type="button" role="tab"
      aria-controls={`${id}-panel-${item.id}`} aria-selected={value === item.id}
      tabIndex={value === item.id ? 0 : -1} onClick={() => onSelect(item.id)}>
      {item.label}
    </button>)}
  </div>;
}
