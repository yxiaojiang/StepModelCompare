// 提供公开注册表单及管理员注册开关。验证码和表单凭证只在当前界面生命周期内使用。
import React, { useEffect, useState } from "react";

import { platformRequest } from "./api.js";
import { useAction, usePanelReady } from "./PlatformControls.jsx";

/** 显示公开注册状态并加载一次性图形验证码，注册成功后引导重新进入登录。 */
export function RegistrationForm({ onLogin }) {
  const [attempt, setAttempt] = useState(0);
  const [page, setPage] = useState(null);
  const [created, setCreated] = useState(null);
  const registration = useAction();
  const current = page?.attempt === attempt ? page : null;

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      const status = await platformRequest("/auth/registration-status", null, { signal });
      const enabled = status.public_registration_enabled;
      const challenge = enabled ? await platformRequest("/auth/registration-captcha", null, { signal }) : null;
      if (!signal.aborted) setPage({ attempt, enabled, challenge });
    }
    load().catch((error) => {
      if (!signal.aborted) setPage({ attempt, enabled: error.status !== 403, error: error.message });
    });
    return () => controller.abort();
  }, [attempt]);

  function refresh() {
    setAttempt((previous) => previous + 1);
  }

  function submit(event) {
    event.preventDefault();
    if (!current?.challenge) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const data = {
      username: fields.get("username").trim(), password: fields.get("password"),
      captcha_token: current.challenge.captcha_token, captcha_answer: fields.get("captcha_answer"),
    };
    void registration.run(async (signal) => {
      try {
        return await platformRequest("/auth/register", null, { data, signal });
      } catch (error) {
        if (!signal.aborted && [403, 422].includes(error.status)) refresh();
        throw error;
      }
    }, (result) => {
      form.reset();
      setPage(null);
      setCreated(result);
    });
  }

  if (created) return <div className="signin-form">
    <p className="platform-feedback" role="status">注册成功。登录后可免费对比 {created.trial_remaining} 次，也可在「绑定企业」中输入邀请码。</p>
    <button className="primary-button" type="button" onClick={onLogin}>前往登录</button>
  </div>;

  if (current?.enabled === false) return <div className="signin-form">
    <p className="body-muted" role="status">公开注册当前已关闭。</p>
    <button className="outline-button" type="button" onClick={refresh}>重新检查</button>
  </div>;

  const challenge = current?.challenge;
  return <form className="signin-form" onSubmit={submit}>
    <label>用户名<input name="username" required maxLength={150} autoComplete="username" /></label>
    <label>密码<input name="password" type="password" required minLength={8} maxLength={1024} autoComplete="new-password" /></label>
    <div className="captcha-controls">
      {challenge && <img src={"data:image/svg+xml," + encodeURIComponent(challenge.svg)}
        width="170" height="48" alt="五位图形验证码" />}
      <button className="outline-button" type="button" onClick={refresh} disabled={registration.busy || !current}>
        刷新验证码
      </button>
    </div>
    <label>验证码<input key={attempt} name="captcha_answer" required maxLength={32} autoComplete="off"
      autoCapitalize="characters" spellCheck={false} disabled={!challenge} /></label>
    {!current && <p className="body-muted" role="status">正在读取注册状态和验证码…</p>}
    {(current?.error || registration.error) &&
      <p className="operation-error" role="alert">{current?.error || registration.error}</p>}
    <button className="primary-button" type="submit" disabled={!challenge || registration.busy}>
      {registration.busy ? "正在注册…" : "注册"}
    </button>
  </form>;
}

/** 向系统管理员显示持久化注册状态，并调用受权限保护的切换 API。 */
export function RegistrationSettings({ token, onExpired, onReady }) {
  const [enabled, setEnabled] = useState(null);
  const [statusError, setStatusError] = useState("");
  const [revision, setRevision] = useState(0);
  const switchAction = useAction(onExpired);
  usePanelReady(enabled === null && !statusError, onReady);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    platformRequest("/auth/registration-status", null, { signal })
      .then((status) => {
        if (!signal.aborted) setEnabled(status.public_registration_enabled);
      })
      .catch((error) => {
        if (!signal.aborted) setStatusError(error.message);
      });
    return () => controller.abort();
  }, [revision]);

  function toggle() {
    const data = { public_registration_enabled: !enabled };
    void switchAction.run((signal) => platformRequest("/admin/settings/registration", token, {
      method: "PATCH", data, signal,
    }), (status) => setEnabled(status.public_registration_enabled));
  }

  return <section className="platform-card registration-settings">
    <h2>公开注册</h2>
    <p className="body-muted" role="status">{enabled === null ? (statusError ? "状态不可用" : "正在读取状态…")
      : enabled ? "允许访客注册试用账号" : "公开注册已关闭"}</p>
    {(statusError || switchAction.error) && <p className="operation-error" role="alert">{statusError || switchAction.error}</p>}
    {statusError
      ? <button className="outline-button" type="button" onClick={() => {
        setStatusError("");
        setRevision((value) => value + 1);
      }}>重新读取状态</button>
      : <button className="primary-button" type="button" onClick={toggle} disabled={enabled === null || switchAction.busy}>
        {enabled ? "关闭公开注册" : "开启公开注册"}
      </button>}
  </section>;
}
