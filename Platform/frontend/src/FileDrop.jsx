/** 展示原生 STEP 文件输入框与拖入反馈，保留键盘操作、原生校验及表单文件序列化。 */
import React, { useRef, useState } from "react";

/** 接收单件或多件 STEP，向 onFiles 传入文件数组；未传回调时仍可通过表单读取输入。 */
export function FileDrop({ children, onFiles, ...props }) {
  const input = useRef(null);
  const [dragging, setDragging] = useState(false);

  return <span className="file-drop" data-dragging={dragging}
    onDragOver={(event) => {
      if (!event.dataTransfer.types.includes("Files")) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = props.disabled ? "none" : "copy";
      if (!props.disabled) setDragging(true);
    }}
    onDragLeave={(event) => {
      if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
    }}
    onDrop={(event) => {
      if (!event.dataTransfer.types.includes("Files")) return;
      event.preventDefault();
      setDragging(false);
      if (props.disabled || !event.dataTransfer.files.length) return;
      const files = Array.from(event.dataTransfer.files);
      if (props.multiple) {
        input.current.files = event.dataTransfer.files;
        onFiles?.(files);
      } else {
        onFiles?.(files.slice(0, 1));
      }
    }}>
    <input {...props} ref={input} type="file" accept=".stp,.step" onChange={(event) => {
      const files = Array.from(event.target.files);
      if (props.multiple || files.length) onFiles?.(files);
      if (!props.multiple) event.target.value = "";
    }} />
    {children}
  </span>;
}
