// 协调登录、单标签页会话持久化、上传、百分比进度轮询与三维对比工作台。
import React, { startTransition, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AccountMenu } from "./AccountMenu.jsx";
import { Administration, BindEnterprise } from "./Administration.jsx";
import { clearTabSession, loadTabSession, login, pollJob, saveTabSession, selectModel, uploadStep } from "./api.js";
import { FileDrop } from "./FileDrop.jsx";
import { GlassTabs } from "./GlassTabs.jsx";
import { ModelLedger } from "./ModelLedger.jsx";
import { AdministrationLoading } from "./PlatformControls.jsx";
import { navigationFor } from "./platform-forms.js";
import { RegistrationForm } from "./Registration.jsx";
import { Breakdown, Modal, Results } from "./results.jsx";
import { Viewer } from "./Viewer.jsx";

const idle = { phase: "idle" };
const roles = { SYS_ADMIN: "系统管理员", ENT_ADMIN: "企业管理员", ENT_USER: "企业用户", TRIAL_USER: "试用用户" };

function interval(ms, signal) {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", stop);
      resolve();
    }, ms);
    function stop() {
      clearTimeout(timer);
      reject(signal.reason);
    }
    signal.addEventListener("abort", stop, { once: true });
  });
}

function SignIn({ onSession, onClose }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [registering, setRegistering] = useState(false);
  const pending = useRef(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function submit(event) {
    event.preventDefault();
    if (pending.current) return;
    const values = new FormData(event.currentTarget);
    const request = new AbortController();
    pending.current = request;
    setBusy(true);
    setError("");
    try {
      const username = values.get("username").trim();
      const data = await login(username, values.get("password"), request.signal);
      if (!request.signal.aborted) onSession({ ...data, username: data.username || username });
    } catch (failure) {
      if (!request.signal.aborted) setError(failure.message);
    } finally {
      if (!request.signal.aborted) setBusy(false);
      pending.current = null;
    }
  }

  return <Modal title={registering ? "注册试用账号" : "登录工作台"} onClose={onClose}>
    <nav className="admin-tabs auth-tabs" aria-label="账号操作">
      <button type="button" aria-pressed={!registering} disabled={busy} onClick={() => setRegistering(false)}>账号登录</button>
      <button type="button" aria-pressed={registering} disabled={busy} onClick={() => setRegistering(true)}>注册试用账号</button>
    </nav>
    {registering ? <RegistrationForm onLogin={() => setRegistering(false)} /> : <form className="signin-form" onSubmit={submit}>
      <label>用户名<input name="username" required maxLength={150} autoComplete="username" autoFocus /></label>
      <label>密码<input name="password" type="password" required maxLength={1024} autoComplete="current-password" /></label>
      {error && <p className="operation-error" role="alert">{error}</p>}
      <button className="primary-button" type="submit" disabled={busy}>{busy ? "正在登录…" : "登录"}</button>
    </form>}
  </Modal>;
}

function describeFile(file) {
  const megabytes = file.size / 1024 ** 2;
  return megabytes >= 1 ? megabytes.toFixed(1) + " MB" : Math.max(1, Math.round(file.size / 1024)) + " KB";
}

function Upload({ file, run, signedIn, busy, onFile, onSubmit, onResume }) {
  const percent = Number.isFinite(run.progress)
    ? Math.max(0, Math.min(100, Math.round(run.progress)))
    : ({ uploading: 3, QUEUED: 5, RUNNING: 15, DONE: 100 }[run.phase] ?? 0);
  const stageText = run.progressText || ({
    uploading: "正在上传查询件…",
    QUEUED: "任务已入队，等待计算",
    RUNNING: "正在对比模型…",
  }[run.phase] ?? "");

  return <section className="side-card" aria-labelledby="upload-title">
    <div className="section-heading"><h2 id="upload-title">提交查询件</h2></div>
    <form className="upload-form" onSubmit={onSubmit}>
      <label>
        <FileDrop disabled={busy} aria-label="选择 STEP 文件" onFiles={([first]) => onFile(first)}>
          <span className="file-action">{file ? "更换查询件" : "拖拽或选择 STEP 文件"}</span>
          <span className="file-caption">.stp / .step</span>
        </FileDrop>
      </label>
      {file && <div className="file-chip"><span title={file.name}>{file.name}</span><span>{describeFile(file)}</span></div>}
      <button className="primary-button" type="submit" disabled={!file || busy}>
        {busy ? `对比进行中 (${percent}%)` : signedIn ? "开始对比" : "登录以继续"}
      </button>
    </form>
    {busy && <div className="job-status progress-card" data-active="true" role="status" aria-live="polite">
      <div className="progress-heading">
        <span className="progress-title">正在比对 STEP</span>
        <output className="progress-percent">{percent}%</output>
      </div>
      <progress className="compare-progress-bar" max="100" value={percent} aria-label="对比任务进度" />
      <span className="progress-stage">{stageText}</span>
    </div>}
    {run.phase === "error" && <div className="job-status">
      <p className="operation-error" role="alert">{run.message}</p>
      {run.resume && <button type="button" className="outline-button" onClick={onResume}>继续查询此任务</button>}
    </div>}
    {run.phase === "DONE" && <p className="job-complete" role="status">对比完成<span>任务 #{run.job}</span></p>}
  </section>;
}

/** 挂载可登录并执行 STEP 检索的工作台。后台 API 通过同源 /api 访问。 */
export function Workbench() {
  const [session, setSession] = useState(() => loadTabSession());
  const [view, setView] = useState(() =>
    navigationFor(session?.role).find(({ id }) => id === session?.view)?.id ?? "workbench");
  const [visitedViews, setVisitedViews] = useState(() => new Set([view]));
  const [adminReady, setAdminReady] = useState(false);
  const [signingIn, setSigningIn] = useState(false);
  const [notice, setNotice] = useState("");
  const [file, setFile] = useState(null);
  const [run, setRun] = useState(idle);
  const [active, setActive] = useState(null);
  const [details, setDetails] = useState(null);
  const [recorded, setRecorded] = useState({});
  const [selectionError, setSelectionError] = useState("");
  const activity = useRef(null);
  const busy = ["uploading", "QUEUED", "RUNNING"].includes(run.phase);
  const result = run.phase === "DONE" ? run.result : null;
  const role = session?.role;
  const navigation = useMemo(() => navigationFor(role), [role]);
  const currentView = navigation.some((item) => item.id === view) ? view : "workbench";

  const signOut = useCallback((message) => {
    activity.current?.abort();
    activity.current = null;
    clearTabSession();
    setSession(null);
    setView("workbench");
    setVisitedViews(new Set(["workbench"]));
    setAdminReady(false);
    setFile(null);
    setRun(idle);
    setActive(null);
    setDetails(null);
    setRecorded({});
    setSelectionError("");
    setNotice(message);
  }, []);
  const expire = useCallback(() => signOut("登录已失效，请重新登录。"), [signOut]);
  const platformProps = { token: session?.access_token, onExpired: expire };

  useEffect(() => () => activity.current?.abort(), []);
  useEffect(() => {
    if (!Number.isFinite(session?.expires_at)) return;
    const remainingMs = session.expires_at - Date.now();
    if (remainingMs <= 0) {
      expire();
      return;
    }
    // 浏览器 setTimeout 最大安全延迟约 24.8 天；24 小时内单次定时器即可准确触发过期退出。
    const clock = setTimeout(expire, Math.min(remainingMs, 2147483647));
    return () => clearTimeout(clock);
  }, [session, expire]);

  async function compare(resumingJob, filename) {
    activity.current?.abort();
    const controller = new AbortController();
    activity.current = controller;
    const { signal } = controller;
    const token = session.access_token;
    let job = resumingJob;
    setActive(null);
    setDetails(null);
    setRecorded({});
    setSelectionError("");
    setRun({
      phase: job ? "QUEUED" : "uploading",
      filename,
      progress: job ? 5 : 3,
      progressText: job ? "正在恢复任务进度…" : "正在上传查询件…",
    });
    try {
      let snapshot = job ? await pollJob(token, job, signal) : await uploadStep(token, file, signal);
      job = snapshot.job_id;
      while (snapshot.status === "QUEUED" || snapshot.status === "RUNNING") {
        if (!job) throw new Error("服务未返回任务编号。");
        signal.throwIfAborted();
        setRun({
          phase: snapshot.status,
          job,
          filename,
          progress: snapshot.progress ?? (snapshot.status === "QUEUED" ? 5 : 15),
          progressText: snapshot.progress_text ?? (snapshot.status === "QUEUED" ? "任务已入队，等待计算" : "正在对比模型…"),
        });
        await interval(snapshot.delay, signal);
        snapshot = await pollJob(token, job, signal);
      }
      signal.throwIfAborted();
      if (snapshot.status !== "DONE" || !job) throw new Error("服务返回了未知任务状态。");
      setRun({ phase: "DONE", job, filename, progress: 100, progressText: "对比完成", result: snapshot });
      setActive(snapshot.candidates?.[0] ?? null);
    } catch (error) {
      if (signal.aborted) return;
      if (error.status === 401) expire();
      else setRun({ phase: "error", job, filename, message: error.message, resume: Boolean(job && !error.terminal) });
    }
  }

  function begin(event) {
    event.preventDefault();
    if (busy || !file) return;
    if (!session) {
      setSigningIn(true);
      return;
    }
    if (!/\.(stp|step)$/i.test(file.name) || !file.size) {
      setRun({ phase: "error", message: "请选择一个非空 .stp 或 .step 文件。" });
      return;
    }
    void compare(null, file.name);
  }

  async function choose(item) {
    setActive(item);
    setSelectionError("");
    if (recorded[item.model_id]) return;
    const signal = activity.current?.signal;
    if (!signal || signal.aborted || !session) return;
    try {
      await selectModel(session.access_token, run.job, item.model_id, signal);
      if (!signal.aborted) setRecorded((previous) => ({ ...previous, [item.model_id]: true }));
    } catch (error) {
      if (signal.aborted) return;
      if (error.status === 401) expire();
      else setSelectionError("选中记录失败。" + error.message);
    }
  }

  function switchView(next) {
    setDetails(null);
    setView(next);
    if (session) setSession(saveTabSession({ ...session, view: next }));
    const visit = () => setVisitedViews((prev) => prev.has(next) ? prev : new Set(prev).add(next));
    // 后台首次挂载可延后，先让标签选中和等待状态响应点击。
    if (next === "admin") startTransition(visit);
    else visit();
  }

  return <>
    <div className="ambient-canvas" aria-hidden="true"><i /><i /><i /></div>
    <div className="topbar-wrap">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3zM12 12l8-4.5M12 12v9M12 12L4 7.5" />
            </svg>
          </span>
          <h1>STEP 模型相似度平台</h1>
        </div>
        <GlassTabs id="mode" label="主工作模式切换" items={navigation} value={currentView}
          onSelect={switchView} variant="platform-nav" />
        <div className="session-actions">
          {session ? (
            <AccountMenu
              username={session.username}
              roleLabel={roles[session.role] ?? "已登录"}
              onSignOut={() => signOut("")}
            />
          ) : (
            <button type="button" className="header-button" onClick={() => setSigningIn(true)}>登录</button>
          )}
        </div>
      </header>
    </div>
    <main className={currentView === "workbench" ? "page workbench-page" : "page"}>
      {notice && <p className="session-notice" role="status">{notice}</p>}
      <div className="layout tab-panel-stage" id="mode-panel-workbench" role="tabpanel"
        aria-labelledby="mode-tab-workbench" hidden={currentView !== "workbench"}>
        <aside className="sidebar" aria-label="查询和结果">
          <Upload file={file} run={run} busy={busy} signedIn={Boolean(session)} onFile={setFile} onSubmit={begin}
            onResume={() => void compare(run.job, run.filename)} />
          <Results result={result} active={active} selected={recorded} onSelect={choose} onDetails={setDetails} />
          {selectionError && <p className="operation-error" role="alert">{selectionError}</p>}
        </aside>
        <Viewer token={session?.access_token} job={result?.job_id}
          fileName={run.filename} candidate={active} onExpired={expire} />
      </div>
      {session && navigation.filter(({ id }) => id !== "workbench").map(({ id }) =>
        <div key={id} className={`tab-panel-stage${id === "admin" ? " administration-stage" : ""}`} id={`mode-panel-${id}`} role="tabpanel"
          aria-labelledby={`mode-tab-${id}`} hidden={currentView !== id}>
          {id === "admin" && currentView === id && !adminReady && <AdministrationLoading />}
          {visitedViews.has(id) && (id === "ledger" ? <ModelLedger {...platformProps} />
            : id === "admin" ? <Administration {...platformProps} initialTab={session.adminTab} ready={adminReady} onReady={setAdminReady}
              active={currentView === id}
              onTabChange={(adminTab) => setSession(saveTabSession({ ...session, adminTab }))} />
              : <BindEnterprise {...platformProps} onBound={() => signOut("企业已绑定，请重新登录以启用企业权限。")} />)}
        </div>)}
    </main>
    {signingIn && <SignIn onClose={() => setSigningIn(false)} onSession={(data) => {
      setSession(saveTabSession(data));
      setNotice("");
      setSigningIn(false);
    }} />}
    {details && <Breakdown candidate={details} onClose={() => setDetails(null)} />}
  </>;
}
