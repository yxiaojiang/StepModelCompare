// 共享台账分页、请求生命周期和企业选择控件。请求只在已登录视图内运行。
import React, { useEffect, useRef, useState } from "react";

import { platformRequest } from "./api.js";

const pageSize = 100;

/** 在首次数据请求有结果或错误时通知 onReady，loading 为真时等待。 */
export function usePanelReady(loading, onReady) {
  useEffect(() => {
    if (!loading) onReady?.();
  }, [loading, onReady]);
}

/** 显示管理后台首屏等待状态，读屏可获取同一状态文案。 */
export function AdministrationLoading() {
  return <div className="administration-loading" role="status">
    <span className="administration-spinner" aria-hidden="true" />
    正在加载管理后台…
  </div>;
}

/** 以 token 读取 path 的游标分页并返回行、状态和导航操作。size 指定页长，retainRows 保留同一筛选的旧行直到请求结束。401 调用 onExpired。 */
export function usePage(path, token, onExpired, size = pageSize, retainRows = false) {
  const [filters, setFilters] = useState({});
  const [history, setHistory] = useState(["0"]);
  const [revision, setRevision] = useState(0);
  const [snapshot, setSnapshot] = useState(null);
  const afterId = history.at(-1);
  const sameQuery = snapshot?.path === path && snapshot.token === token && snapshot.filters === filters;
  const current = sameQuery && snapshot.afterId === afterId && snapshot.revision === revision;
  const rows = current || (retainRows && sameQuery) ? snapshot.rows : [];
  const [error, loading] = current ? [snapshot.error, false] : ["", true];
  const hasNext = current && snapshot.hasNext;
  const lookAhead = size < pageSize;

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    // 可指定条数的接口多取一条判断是否还有下一页，翻页游标仍取最后一条可见记录。
    const query = { ...filters, after_id: afterId, limit: lookAhead ? size + 1 : undefined };
    platformRequest(path, token, { query, signal })
      .then((records) => {
        if (!signal.aborted) setSnapshot({
          path, token, filters, afterId, revision, rows: lookAhead ? records.slice(0, size) : records, error: "",
          hasNext: lookAhead ? records.length > size : records.length === size,
        });
      })
      .catch((failure) => {
        if (signal.aborted) return;
        if (failure.status === 401) onExpired();
        setSnapshot({ path, token, filters, afterId, revision, rows: [], error: failure.message });
      });
    return () => controller.abort();
  }, [path, token, filters, afterId, revision, onExpired, size, lookAhead]);

  return {
    rows, error, loading, filters, number: history.length, hasNext,
    apply(query) { setFilters(query); setHistory(["0"]); },
    refresh() { setRevision((value) => value + 1); },
    back() { setHistory((previous) => previous.length > 1 ? previous.slice(0, -1) : previous); },
    next() {
      const cursor = rows.at(-1)?.id ?? rows.at(-1)?.rule_id;
      if (hasNext) setHistory((previous) => [...previous, cursor]);
    },
  };
}

/** 执行一次表单或行操作，屏蔽重复提交，返回进行中状态、错误和操作入口。 */
export function useAction(onExpired) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const action = useRef(null);
  useEffect(() => () => action.current?.abort(), []);

  async function run(execute, onSuccess) {
    if (action.current) return;
    const controller = new AbortController();
    const { signal } = controller;
    action.current = controller;
    setBusy(true);
    setError("");
    try {
      const result = await execute(signal);
      if (!signal.aborted) onSuccess(result);
    } catch (failure) {
      if (!signal.aborted) {
        if (failure.status === 401 && onExpired) onExpired();
        else setError(failure.message);
      }
    } finally {
      action.current = null;
      if (!signal.aborted) setBusy(false);
    }
  }

  return { busy, error, run };
}

/**
 * 按游标加载管理端企业选项。token 限定快照归属，revision 触发刷新，active 控制请求生命周期。
 * 返回企业列表、错误文案与首次加载状态；请求失败时由本钩子处理，401 调用 onExpired。
 */
export function useEnterprises(token, onExpired, revision = 0, active = true) {
  const [snapshot, setSnapshot] = useState(null);
  useEffect(() => {
    if (!active) return undefined;
    const controller = new AbortController();
    const { signal } = controller;
    let pending = false;

    async function load() {
      if (signal.aborted || pending || document.hidden) return;
      pending = true;
      try {
        const rows = [];
        let afterId = "0";
        while (true) {
          const page = await platformRequest("/admin/enterprises", token, { query: { after_id: afterId }, signal });
          signal.throwIfAborted();
          rows.push(...page);
          if (page.length < pageSize) break;
          afterId = page.at(-1).id;
        }
        setSnapshot({ token, rows, error: "" });
      } catch (failure) {
        if (signal.aborted) return;
        if (failure.status === 401) {
          onExpired();
          return;
        }
        // 瞬时故障时保留同令牌的完整列表，避免下拉选项被清空并丢失当前企业筛选。
        const retryable = !failure.status || failure.status === 429 || failure.status >= 500;
        setSnapshot((previous) => retryable && previous?.token === token && previous.error === ""
          ? previous : { token, rows: [], error: failure.message });
      } finally {
        pending = false;
      }
    }

    function refresh() { void load(); }

    refresh();
    const timer = window.setInterval(refresh, 5000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [active, token, onExpired, revision]);
  return snapshot && snapshot.token === token
    ? { rows: snapshot.rows, error: snapshot.error, loading: false }
    : { rows: [], error: "", loading: active };
}

/** 渲染 page 的空状态、错误和分页。inlineLoading 将加载提示放在页码位置，避免改变分页区高度。 */
export function Pagination({ page, inlineLoading = false }) {
  return <>
    {page.error && <p className="operation-error" role="alert">{page.error}</p>}
    {page.loading && !inlineLoading && <p className="body-muted" role="status">正在加载…</p>}
    {!page.error && !page.loading && page.rows.length === 0 && <p className="body-muted">暂无记录。</p>}
    <div className="platform-pager">
      <button className="outline-button" type="button" onClick={page.back} disabled={page.number === 1 || page.loading}>上一页</button>
      <span aria-live={inlineLoading ? "polite" : undefined}>{inlineLoading && page.loading ? "正在加载…" : `第 ${page.number} 页`}</span>
      <button className="outline-button" type="button" onClick={page.next} disabled={!page.hasNext}>下一页</button>
    </div>
  </>;
}

/** 显示格式化后的 value。animate 为真时仅对数值变化滚动，读屏只读取当前数字。 */
export function RollingNumber({ value, animate = true }) {
  const [change, setChange] = useState({ value, previous: null });
  if (change.value !== value || (!animate && change.previous !== null)) {
    setChange({ value, previous: animate ? change.value : null });
  }
  return <span className="rolling-number">
    <span className="rolling-number-label">{value}</span>
    <span key={change.value} className="rolling-number-track" data-roll={change.previous !== null} aria-hidden="true"
      onAnimationEnd={() => setChange({ value: change.value, previous: null })}>
      {change.previous !== null && <span className="rolling-number-previous">
        {change.previous}
      </span>}
      <span className="rolling-number-current">{change.value}</span>
    </span>
  </span>;
}

/** 使用管理端企业记录创建选择器，传入空选项名称和标准 select 属性。 */
export function EnterpriseSelect({ enterprises, emptyLabel, className = "", ...props }) {
  return <select className={`enterprise-select ${className}`.trim()} {...props}>
    <button type="button"><selectedcontent className="enterprise-selected-option" /></button>
    <option value="">{emptyLabel}</option>
    {enterprises.map((row) => {
      const pending = Number(row.pending_total) || 0;
      const label = `${row.name} · ${row.code}`;
      return <option key={row.id} value={row.id} aria-label={`${label}${pending > 0 ? `，待审核 ${pending}` : ""}`}>
        <span className="enterprise-option-label">{label}</span>
        {pending > 0 && <span className="enterprise-pending-count" title={`待审核 ${pending} 个模型`}>
          <span className="enterprise-option-separator" aria-hidden="true">{"\u00a0"}</span>{pending}
        </span>}
      </option>;
    })}
  </select>;
}

/** 格式化服务端 ISO 日期，空值和无效值显示占位。 */
export function dateLabel(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString("zh-CN", { hour12: false });
}
