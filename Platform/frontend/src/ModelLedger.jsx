// 展示模型台账、批量上传和审核反馈。后台接口按角色独立实施数据范围校验。
import React, { useEffect, useId, useLayoutEffect, useRef, useState } from "react";

import { platformRequest } from "./api.js";
import { FileDrop } from "./FileDrop.jsx";
import { dateLabel, EnterpriseSelect, Pagination, RollingNumber, useAction, usePage, usePanelReady } from "./PlatformControls.jsx";
import { reviewPayload } from "./platform-forms.js";

const statuses = {
  PENDING: "待审核", INDEXING: "索引中", APPROVED: "已入库",
  PARSE_FAILED: "解析失败", REJECTED: "已驳回",
};
const uploadReasons = {
  ENTERPRISE_STORAGE_QUOTA: "企业存储配额不足",
  INVALID_EXTENSION_OR_HEADER: "扩展名或 STEP 文件头无效",
  FILE_TOO_LARGE: "文件超过大小上限",
};
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const ledgerPageSize = 30;

function LedgerMetrics({ summary, scope, onRefresh, animate }) {
  const { model_total: count, pending_total: pending, approved_total: approved, selection_total: selections } = summary.data ?? {};
  const total = Number(count) || 0;
  const metrics = [
    { label: "模型台账", value: count, caption: "五种状态的模型总数", tone: "blue", ratio: total ? 1 : 0 },
    { label: "待人工审核", value: pending, caption: "等待管理员处理", tone: "amber", ratio: total ? Number(pending) / total : 0 },
    { label: "已入库可检索", value: approved, caption: "已完成索引", tone: "green", ratio: total ? Number(approved) / total : 0 },
    { label: "历史选中次数", value: selections, caption: "模型被选中的累计次数", tone: "purple" },
  ];
  return <section className="ledger-summary" aria-label="企业台账统计" aria-busy={Boolean(summary.loading)}>
    <p className="ledger-summary-scope">统计范围 <strong>{scope}</strong></p>
    <div className="ledger-metrics">
      {metrics.map(({ label, value, caption, tone, ratio }) => <article key={label} className={`platform-card metric-card ${tone}`}>
        <div>
          <div className="metric-label">{label}</div>
          <div className="metric-value">
            {value === undefined ? "—" : <RollingNumber value={number.format(value)} animate={animate} />}
          </div>
          <div className="metric-caption">{caption}</div>
        </div>
        {ratio === undefined
          ? <span className="metric-icon" aria-hidden="true">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1">
              <path d="M6 17v-4m6 4V7m6 10v-7" strokeLinecap="round" />
            </svg>
          </span>
          : <span className="metric-icon" aria-hidden="true">
            <svg width="42" height="42" viewBox="0 0 42 42" fill="none" strokeWidth="4">
              <circle cx="21" cy="21" r="16" stroke="currentColor" opacity=".18" />
              <circle cx="21" cy="21" r="16" stroke="currentColor" pathLength="100"
                strokeDasharray={`${ratio * 100} 100`} transform="rotate(-90 21 21)" />
            </svg>
          </span>}
      </article>)}
    </div>
    {summary.error && <div className="ledger-summary-error">
      <p className="operation-error" role="alert">统计加载失败。{summary.error}</p>
      <button type="button" className="outline-button" onClick={onRefresh}>重试统计</button>
    </div>}
  </section>;
}

function FeatureSummary({ payload }) {
  const id = useId();
  const version = payload.feature_version ?? "查看特征";
  const dimensions = payload.d6_obb?.dims_sorted_mm;
  const pmi = payload.d3_pmi;
  const facts = [
    ["包围盒", Array.isArray(dimensions) && dimensions.length === 3 && dimensions.every(Number.isFinite)
      ? dimensions.map((value) => number.format(value)).join(" × ") + " mm" : "—"],
    ["原始面数", payload.topology?.raw_face_count ?? "—"],
    ["语义 PMI", pmi?.has_pmi ? `${pmi.pmi_count ?? "有"}` : pmi?.has_pmi === false ? "无 PMI" : "—"],
  ];
  const content = <>
    <dl>{facts.map(([label, value]) => <React.Fragment key={label}><dt>{label}</dt><dd>{value}</dd></React.Fragment>)}</dl>
    <details className="feature-raw">
      <summary>完整特征数据</summary>
      <pre tabIndex={0}>{JSON.stringify(payload, null, 2)}</pre>
    </details>
  </>;
  // 支持锚定的浏览器将摘要提升至顶层，避免被台账滚动容器裁切。
  if (typeof HTMLElement.prototype.showPopover === "function" && CSS.supports("position-area", "block-end")) {
    return <>
      <button type="button" className="feature-trigger" popoverTarget={id}>{version}</button>
      <div id={id} className="feature-pop" popover="auto" role="group" aria-label="模型特征摘要">{content}</div>
    </>;
  }
  return <details className="feature-detail"><summary className="feature-trigger">{version}</summary>
    <div className="feature-pop">{content}</div>
  </details>;
}

async function copyMd5(hash) {
  try {
    await navigator.clipboard.writeText(hash);
  } catch {
    // 内网 HTTP 上 Clipboard API 可能不可用，借助临时文本域保留复制操作。
    const previousFocus = document.activeElement;
    const field = document.createElement("textarea");
    field.className = "clipboard-buffer";
    field.value = hash;
    field.readOnly = true;
    document.body.append(field);
    try {
      field.select();
      if (!document.execCommand("copy")) throw new Error("浏览器未允许复制");
    } finally {
      field.remove();
      previousFocus?.focus({ preventScroll: true });
    }
  }
}

function UploadBatch({ admin, enterprises, token, onExpired, onUploaded }) {
  const [result, setResult] = useState(null);
  const [files, setFiles] = useState([]);
  const upload = useAction(onExpired);

  function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const body = new FormData();
    for (const file of values.getAll("files[]")) body.append("files[]", file);
    const path = admin ? "/models/batch-upload" : "/client/models/batch-upload";
    const query = admin ? { enterprise_id: values.get("enterprise_id") } : {};
    setResult(null);
    void upload.run((signal) => platformRequest(path, token, { query, body, method: "POST", signal }), (data) => {
      setResult(data);
      form.reset();
      onUploaded();
    });
  }

  return <section className="platform-card">
    <div className="platform-heading">
      <div>
        <h2>{admin ? "管理员直传" : "企业批量上传"}</h2>
        <p className="card-description">{admin ? "批量导入 STEP 模型，自动进入索引。" : "批量导入 STEP 模型并提交人工审核。"}</p>
      </div>
    </div>
    <form className={`platform-form ledger-upload ${admin ? "with-enterprise" : ""}`} onSubmit={submit} onReset={() => setFiles([])}>
      {admin && <label>入库企业<EnterpriseSelect name="enterprise_id" required
        enterprises={enterprises.filter((row) => row.status === "ACTIVE")} emptyLabel="选择企业" /></label>}
      <label>STEP 文件
        <FileDrop name="files[]" multiple required onFiles={setFiles} aria-label="STEP 文件">
          <span className="file-action" title={files[0]?.name}>{files.length
            ? `已选 ${files.length} 件（${files[0].name}）` : "拖拽 .stp / .step 到此处，或点击浏览文件"}</span>
          <span className="file-caption" aria-hidden="true">可多选</span>
        </FileDrop>
      </label>
      <button type="submit" className="primary-button" disabled={upload.busy}>
        {upload.busy ? "正在上传…" : admin ? "上传并进入索引" : "上传并提交审核"}
      </button>
    </form>
    {upload.error && <p className="operation-error" role="alert">{upload.error}</p>}
    {result && <details className="platform-feedback" open>
      <summary>已接收 {result.accepted.length} · 重复 {result.skipped_duplicates.length} · 拒收 {result.rejected.length}</summary>
      <ul>
        {result.accepted.map((row) => <li key={row.model_id}>{row.model_name} · {statuses[row.status]}</li>)}
        {result.skipped_duplicates.map((row, index) => <li key={`duplicate-${index}`}>
          {row.model_name} · 已有同 MD5 记录（{statuses[row.existing_status]}）
        </li>)}
        {result.rejected.map((row, index) => <li key={`rejected-${index}`}>
          {row.filename} · {uploadReasons[row.reason] ?? row.reason}
        </li>)}
      </ul>
    </details>}
  </section>;
}

function ReviewBatch({ selected, token, onExpired, onReviewed, rows, pageReady, disabled }) {
  const [action, setAction] = useState("approve");
  const [result, setResult] = useState(null);
  const [statusError, setStatusError] = useState("");
  const review = useAction(onExpired);

  useEffect(() => {
    if (!pageReady || !result) return undefined;
    const indexing = result.filter((row) => row.status === "INDEXING");
    if (indexing.length === 0) return undefined;
    const current = new Map(rows.map((row) => [row.id, row.status]));
    const missing = indexing.map((row) => row.model_id).filter((id) => !current.has(id));
    const controller = new AbortController();
    const { signal } = controller;

    function update() {
      const next = result.map((row) => {
        const status = current.get(row.model_id);
        return row.status === "INDEXING" && ["APPROVED", "PARSE_FAILED"].includes(status) ? { ...row, status } : row;
      });
      if (next.some((row, index) => row !== result[index])) {
        setResult((previous) => previous === result ? next : previous);
      }
    }

    // 待审核筛选或翻页会隐藏已审核模型，按编号补查，避免把未出现在本页误判为索引完成。
    if (missing.length) {
      platformRequest("/admin/models", token, { query: { model_ids: missing }, signal })
        .then((records) => {
          if (signal.aborted) return;
          for (const row of records) current.set(row.id, row.status);
          setStatusError("");
          update();
        })
        .catch((failure) => {
          if (signal.aborted) return;
          if (failure.status === 401) onExpired();
          else {
            setStatusError("部分模型的索引状态查询失败，请刷新台账重试。");
            update();
          }
        });
    } else {
      setStatusError("");
      update();
    }
    return () => controller.abort();
  }, [onExpired, pageReady, result, rows, token]);

  function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setResult(null);
    setStatusError("");
    void review.run((signal) => {
      const data = reviewPayload(selected, action, {
        publicDemo: values.get("public_demo") === "on", reason: values.get("reason") ?? "",
      });
      return platformRequest("/admin/models/batch-review", token, { data, signal });
    }, (data) => {
      setResult(data.results);
      form.reset();
      onReviewed();
    });
  }

  return <>
    <form className="platform-form platform-form-inline review-form" onSubmit={submit}>
      <p className="review-selection" aria-live="polite">{selected.size ? `已选 ${selected.size} 件待审核模型` : "当前未勾选待审核模型"}</p>
      <select aria-label="审核决定" value={action} onChange={(event) => setAction(event.target.value)}>
        <option value="approve">通过并进入索引</option>
        <option value="reject">驳回</option>
      </select>
      {action === "approve"
        ? <label className="platform-check"><input name="public_demo" type="checkbox" /> 设为公开演示模型</label>
        : <input aria-label="驳回原因" name="reason" placeholder="输入驳回原因…" maxLength={512} required />}
      <button className="primary-button" type="submit" disabled={review.busy || disabled || selected.size === 0}>
        {review.busy ? "正在审核…" : `提交审核（${selected.size} 件）`}
      </button>
    </form>
    {review.error && <p className="operation-error" role="alert">{review.error}</p>}
    {result && <details className="platform-feedback" open>
      <summary>审核成功 {result.filter((row) => row.status_code === 200).length} / {result.length} 件</summary>
      <ul>{result.map((row) => <li key={row.model_id}>
        模型 #{row.model_id} · {statuses[row.status] ?? "已处理或不存在"}
        {row.warning_code === "MODEL_SOURCE_CLEANUP_FAILED" && " · 原件清理失败"}
      </li>)}</ul>
      {statusError && <p role="status">{statusError}</p>}
    </details>}
  </>;
}

/** 挂载企业或管理员台账。401 调用 onExpired，首屏完成通知 onReady。管理页传入 summary，回调处理企业范围变化与手动刷新。 */
export function ModelLedger({ token, onExpired, admin = false, enterprises = [], summary, animateSummary, onScopeChange, onSummaryRefresh, onReady }) {
  const page = usePage(admin ? "/admin/models" : "/enterprise/models", token, onExpired, ledgerPageSize, true);
  const [hasPaged, setHasPaged] = useState(false);
  const [filterTableHeight, setFilterTableHeight] = useState(0);
  const table = useRef(null);
  const shownPage = useRef(1);
  const [selected, setSelected] = useState(() => new Set());
  const [copyNotice, setCopyNotice] = useState(null);
  const pending = page.rows.filter((row) => row.status === "PENDING");
  const allSelected = pending.length > 0 && pending.every((row) => selected.has(row.id));
  const enterpriseNames = new Map(enterprises.map((row) => [row.id, row.name]));
  const pageReady = !page.loading && !page.error;
  const summaryEnterpriseId = summary?.enterpriseId;
  const scope = summaryEnterpriseId ? (enterpriseNames.get(summaryEnterpriseId) ?? `企业 #${summaryEnterpriseId}`) : "全部企业";
  const pendingTableHeight = page.loading ? filterTableHeight : 0;
  const fixedTableHeight = hasPaged || page.hasNext;

  usePanelReady(page.loading || summary?.loading, onReady);
  useLayoutEffect(() => {
    if (page.loading) return;
    setFilterTableHeight(0);
    if (shownPage.current === page.number) return;
    // 翻页只将表格内部移到新页首行，保留浏览器窗口的滚动位置。
    shownPage.current = page.number;
    if (table.current) table.current.scrollTop = 0;
  }, [page.loading, page.number]);
  useEffect(() => {
    if (!copyNotice?.copied) return undefined;
    const timer = setTimeout(() => setCopyNotice(null), 2400);
    return () => clearTimeout(timer);
  }, [copyNotice]);

  async function copy(hash) {
    try {
      await copyMd5(hash);
      setCopyNotice({ copied: true });
    } catch {
      setCopyNotice({ copied: false, hash });
    }
  }

  function refresh() {
    setSelected(new Set());
    page.refresh();
    onSummaryRefresh?.();
  }

  function applyFilters(filters) {
    // 等待后台返回时保留原表格占位，避免清空旧行造成页面滚动范围骤减。
    if (admin) setFilterTableHeight(table.current?.offsetHeight ?? 0);
    setSelected(new Set());
    setHasPaged(false);
    page.apply(filters);
    onScopeChange?.(filters.enterprise_id || "");
  }

  function turnPage(direction) {
    setSelected(new Set());
    setHasPaged(true);
    page[direction]();
  }

  function search(event) {
    event.preventDefault();
    applyFilters(Object.fromEntries(new FormData(event.currentTarget)));
  }

  function changeFilter(event) {
    const { name, value } = event.currentTarget;
    applyFilters({ ...page.filters, [name]: value });
  }

  return <div className="platform-stack">
    {admin && <LedgerMetrics summary={summary} scope={scope} onRefresh={onSummaryRefresh} animate={animateSummary} />}
    <UploadBatch admin={admin} enterprises={enterprises} token={token} onExpired={onExpired} onUploaded={refresh} />
    <section className="platform-card">
      <div className="platform-heading">
        <div>
          <h2 id="ledger-heading">{admin ? "模型台账与审核" : "企业模型台账"}</h2>
          <p className="card-description">{admin ? "勾选待审核模型可批量通过或驳回。点击 MD5 复制完整哈希。" : "点击 MD5 复制完整哈希。"}</p>
        </div>
        <button type="button" className="outline-button" onClick={refresh}>刷新台账</button>
      </div>
      <form className={`platform-form ledger-filters ${admin ? "with-enterprise" : ""}`} onSubmit={search}>
        <label>状态<select name="status" onChange={changeFilter}>
          <option value="">全部状态</option>
          {Object.entries(statuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        {admin && <label>所属企业<EnterpriseSelect name="enterprise_id" enterprises={enterprises} emptyLabel="全部企业"
          onChange={changeFilter} /></label>}
        <label>模型名称<input name="name" placeholder="如 PLATE-001" maxLength={255} /></label>
        <label>MD5<input name="md5" placeholder="完整 MD5" pattern="[a-fA-F0-9]{32}" maxLength={32} /></label>
        <label>上传人编号<input name="uploader_id" placeholder="数字编号" inputMode="numeric" pattern="[1-9][0-9]{0,18}" /></label>
        <button className="outline-button" type="submit">筛选</button>
      </form>
      {admin && <ReviewBatch selected={selected} token={token} onExpired={onExpired} onReviewed={refresh}
        rows={page.rows} pageReady={pageReady} disabled={page.loading} />}
      {(page.rows.length > 0 || fixedTableHeight || pendingTableHeight > 0) && <div className="platform-table-wrap ledger-table-wrap" tabIndex={0}
        ref={table} data-paged={fixedTableHeight} style={pendingTableHeight ? { blockSize: pendingTableHeight } : undefined}
        aria-busy={page.loading} role="region" aria-labelledby="ledger-heading">
        <table className="platform-table" aria-label="模型台账">
          <thead><tr>
            {admin && <th><input type="checkbox" aria-label="选择本页全部待审模型" checked={allSelected}
              disabled={page.loading || pending.length === 0}
              onChange={(event) => setSelected(new Set(event.target.checked ? pending.map((row) => row.id) : []))} /></th>}
            <th>模型名称</th>{admin && <th>所属企业</th>}<th>状态</th><th>MD5</th><th>上传 / 入库日期</th>
            <th>上传人</th><th>特征摘要</th><th>选中次数</th><th>诊断</th>
          </tr></thead>
          <tbody>{page.rows.map((row) => <tr key={row.id} className={selected.has(row.id) ? "is-selected" : undefined}>
            {admin && <td>{row.status === "PENDING" && <input type="checkbox" aria-label={`选择模型 ${row.model_name} #${row.id}`}
              checked={selected.has(row.id)} disabled={page.loading} onChange={(event) => {
                const next = new Set(selected);
                if (event.target.checked) next.add(row.id);
                else next.delete(row.id);
                setSelected(next);
              }} />}</td>}
            <td><strong>{row.model_name}</strong><small>#{row.id}</small></td>
            {admin && <td>{enterpriseNames.get(row.enterprise_id) ?? row.enterprise_id ?? "—"}</td>}
            <td><span className={`model-status ${row.status.toLowerCase()}`}>{statuses[row.status]}</span>
              {row.is_public_demo && <small>公开演示</small>}</td>
            <td><button type="button" className="md5-button" title={row.md5} aria-label={`复制 MD5：${row.md5}`}
              onClick={() => void copy(row.md5)}>{row.md5.slice(0, 14)}…{row.md5.slice(-5)}</button></td>
            <td>{dateLabel(row.uploaded_at)}{row.approved_at && <small>入库 {dateLabel(row.approved_at)}</small>}</td>
            <td>{row.uploader_name}<small>#{row.uploader_id}</small></td>
            <td>{row.feature_payload ? <FeatureSummary payload={row.feature_payload} /> : "—"}</td>
            <td>{row.selected_count}</td><td>{row.reject_or_error_reason ?? "—"}</td>
          </tr>)}</tbody>
        </table>
      </div>}
      <Pagination inlineLoading page={{
        ...page,
        next() { turnPage("next"); },
        back() { turnPage("back"); },
      }} />
    </section>
    <div className="copy-toast" data-visible={Boolean(copyNotice)} data-manual={copyNotice?.copied === false} role="status">
      {copyNotice?.copied ? "已复制完整 MD5" : copyNotice?.hash && <>请手动复制 MD5 <code>{copyNotice.hash}</code>
        <button type="button" aria-label="关闭复制提示" onClick={() => setCopyNotice(null)}>×</button></>}
    </div>
  </div>;
}
