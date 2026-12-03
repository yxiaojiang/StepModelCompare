/** 液态玻璃账户菜单与本地预设头像。头像按标签页账号存于浏览器，账户操作由上层处理。 */
import React, { useEffect, useId, useRef, useState } from "react";

const AVATAR_PREFIX = "step_platform_avatar_v1:";

/** 12 套内置彩色插画头像（纯矢量 SVG，离线可用、缩放清晰）。 */
export const PRESET_AVATARS = [
  {
    id: "daisy",
    label: "山峦雏菊",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#c4a5ff" />
        <circle cx="32" cy="14" r="5.5" fill="#ffd166" />
        <path d="M0 44 L16 26 L30 40 L44 24 L64 44 L64 64 L0 64 Z" fill="#9a82d9" />
        <path d="M16 26 L21 32 L12 32 Z M44 24 L50 31 L39 31 Z" fill="#f8fafc" />
        <g transform="translate(36 42)">
          {[0, 45, 90, 135, 180, 225, 270, 315].map((deg) => (
            <ellipse key={deg} rx="3.4" ry="9" transform={`rotate(${deg}) translate(0 -9)`} fill="#ffffff" stroke="#312e81" strokeWidth="1" />
          ))}
          <circle r="4.5" fill="#fbbf24" stroke="#312e81" strokeWidth="1" />
        </g>
      </svg>
    ),
  },
  {
    id: "sailboat",
    label: "碧海帆船",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#f9a03f" />
        <rect y="0" width="64" height="26" fill="#fde68a" />
        <path d="M0 44 Q16 38 32 44 T64 44 L64 64 L0 64 Z" fill="#0e7490" />
        <path d="M0 52 Q16 47 32 52 T64 52 L64 64 L0 64 Z" fill="#155e75" />
        <path d="M14 40 L50 40 L45 48 L19 48 Z" fill="#1e293b" stroke="#ffffff" strokeWidth="1.2" />
        <rect x="26" y="32" width="12" height="8" rx="1.5" fill="#fef3c7" stroke="#1e293b" strokeWidth="1.2" />
        <line x1="32" y1="14" x2="32" y2="32" stroke="#1e293b" strokeWidth="2" />
        <path d="M33 15 L48 31 L33 31 Z" fill="#ef4444" />
        <path d="M31 18 L20 31 L31 31 Z" fill="#ffffff" />
      </svg>
    ),
  },
  {
    id: "pavilion",
    label: "晚霞亭阁",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#f4a28c" />
        <circle cx="32" cy="24" r="14" fill="#fde2d2" />
        <path d="M0 44 Q20 34 40 42 T64 40 L64 64 L0 64 Z" fill="#6b4e4e" />
        <rect x="16" y="42" width="32" height="14" fill="#8d5b5b" />
        <path d="M12 42 Q32 34 52 42 L48 36 Q32 30 16 36 Z" fill="#0f766e" />
        <path d="M18 35 Q32 28 46 35 L42 30 Q32 25 22 30 Z" fill="#14b8a6" />
        <rect x="28" y="47" width="8" height="9" rx="4" fill="#3b2626" />
      </svg>
    ),
  },
  {
    id: "shiba",
    label: "草地萌犬",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#a7d478" />
        <ellipse cx="32" cy="56" rx="22" ry="12" fill="#84b855" />
        <path d="M20 26 L16 12 L28 20 Z M44 26 L48 12 L36 20 Z" fill="#d97706" />
        <circle cx="32" cy="34" r="15" fill="#f59e0b" />
        <path d="M21 36 Q32 28 43 36 Q42 48 32 48 Q22 48 21 36 Z" fill="#fffbeb" />
        <circle cx="26" cy="32" r="2.2" fill="#1e293b" />
        <circle cx="38" cy="32" r="2.2" fill="#1e293b" />
        <ellipse cx="32" cy="37" rx="3" ry="2.2" fill="#1e293b" />
        <path d="M29 41 Q32 44 35 41" fill="none" stroke="#1e293b" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    id: "cactus",
    label: "沙漠绿洲",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#fef08a" />
        <circle cx="48" cy="16" r="7" fill="#fb923c" />
        <path d="M0 46 Q32 38 64 46 L64 64 L0 64 Z" fill="#d9a05b" />
        <rect x="27" y="18" width="10" height="34" rx="5" fill="#15803d" />
        <path d="M27 32 H19 V24" fill="none" stroke="#15803d" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M37 28 H45 V21" fill="none" stroke="#15803d" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="32" cy="17" r="3.2" fill="#f43f5e" />
        <circle cx="19" cy="21" r="2.4" fill="#fb7185" />
      </svg>
    ),
  },
  {
    id: "prism",
    label: "三维棱镜",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#1e3a8a" />
        <circle cx="32" cy="32" r="24" fill="#2563eb" opacity="0.35" />
        <polygon points="32,12 50,22 32,32 14,22" fill="#93c5fd" />
        <polygon points="14,22 32,32 32,52 14,42" fill="#3b82f6" />
        <polygon points="50,22 32,32 32,52 50,42" fill="#1d4ed8" />
        <polyline points="32,12 50,22 50,42 32,52 14,42 14,22 32,12" fill="none" stroke="#e0f2fe" strokeWidth="1.4" />
        <line x1="32" y1="32" x2="32" y2="52" stroke="#e0f2fe" strokeWidth="1.2" />
      </svg>
    ),
  },
  {
    id: "lighthouse",
    label: "星夜灯塔",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#0f172a" />
        <circle cx="14" cy="14" r="1.4" fill="#fef08a" />
        <circle cx="50" cy="12" r="1.8" fill="#fef08a" />
        <circle cx="46" cy="24" r="1.2" fill="#e2e8f0" />
        <polygon points="35,20 64,12 64,28" fill="#fde047" opacity="0.35" />
        <path d="M0 50 Q20 44 40 50 T64 48 L64 64 L0 64 Z" fill="#1e40af" />
        <polygon points="27,52 37,52 35,24 29,24" fill="#f8fafc" />
        <rect x="28.3" y="31" width="7.4" height="5" fill="#ef4444" />
        <rect x="27.6" y="41" width="8.8" height="5" fill="#ef4444" />
        <rect x="29" y="18" width="6" height="6" fill="#fde047" />
        <polygon points="27,18 37,18 32,12" fill="#ef4444" />
      </svg>
    ),
  },
  {
    id: "pines",
    label: "晨曦松林",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#fde68a" />
        <circle cx="32" cy="26" r="12" fill="#fb923c" />
        <polygon points="8,54 20,26 32,54" fill="#14532d" />
        <polygon points="26,56 40,22 54,56" fill="#166534" />
        <polygon points="42,56 54,32 64,56" fill="#15803d" />
        <rect y="52" width="64" height="12" fill="#0f766e" />
      </svg>
    ),
  },
  {
    id: "planet",
    label: "星环漫游",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#312e81" />
        <circle cx="14" cy="18" r="1.5" fill="#f8fafc" />
        <circle cx="52" cy="16" r="2" fill="#fde68a" />
        <circle cx="18" cy="50" r="1.4" fill="#93c5fd" />
        <circle cx="32" cy="32" r="13" fill="#38bdf8" />
        <path d="M22 28 Q32 24 42 29" fill="none" stroke="#bae6fd" strokeWidth="2.5" strokeLinecap="round" />
        <ellipse cx="32" cy="33" rx="24" ry="6.5" transform="rotate(-18 32 33)" fill="none" stroke="#fbbf24" strokeWidth="3.2" />
      </svg>
    ),
  },
  {
    id: "shades",
    label: "复古墨镜",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#0f766e" />
        <circle cx="14" cy="14" r="3" fill="#14b8a6" />
        <circle cx="50" cy="48" r="4" fill="#14b8a6" />
        <circle cx="48" cy="15" r="2.5" fill="#5eead4" />
        <g transform="rotate(-12 32 32)">
          <rect x="9" y="24" width="20" height="15" rx="6" fill="#facc15" stroke="#1e293b" strokeWidth="2" />
          <rect x="35" y="24" width="20" height="15" rx="6" fill="#facc15" stroke="#1e293b" strokeWidth="2" />
          <line x1="29" y1="30" x2="35" y2="30" stroke="#1e293b" strokeWidth="2.5" />
          <line x1="13" y1="29" x2="25" y2="29" stroke="#1e293b" strokeWidth="1.8" />
          <line x1="13" y1="34" x2="25" y2="34" stroke="#1e293b" strokeWidth="1.8" />
          <line x1="39" y1="29" x2="51" y2="29" stroke="#1e293b" strokeWidth="1.8" />
          <line x1="39" y1="34" x2="51" y2="34" stroke="#1e293b" strokeWidth="1.8" />
        </g>
      </svg>
    ),
  },
  {
    id: "origami",
    label: "晴空纸鹤",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#60a5fa" />
        <circle cx="16" cy="46" r="10" fill="#dbeafe" />
        <circle cx="28" cy="48" r="12" fill="#eff6ff" />
        <circle cx="46" cy="46" r="11" fill="#dbeafe" />
        <polygon points="14,24 34,30 28,42" fill="#f87171" />
        <polygon points="34,30 52,18 40,38" fill="#fca5a5" />
        <polygon points="28,42 34,30 40,38" fill="#ef4444" />
        <polygon points="48,20 56,22 50,25" fill="#fef08a" />
      </svg>
    ),
  },
  {
    id: "gear",
    label: "精密工坊",
    render: () => (
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" fill="#334155" />
        <g transform="translate(32 32)" fill="#fbbf24">
          {[0, 45, 90, 135, 180, 225, 270, 315].map((deg) => (
            <rect key={deg} x="-4" y="-21" width="8" height="8" rx="1.8" transform={`rotate(${deg})`} />
          ))}
          <circle r="15" />
          <circle r="7.5" fill="#334155" />
          <circle r="3" fill="#38bdf8" />
        </g>
      </svg>
    ),
  },
];

function defaultAvatarId(username) {
  if (!username) return PRESET_AVATARS[0].id;
  let hash = 0;
  for (let i = 0; i < username.length; i += 1) {
    hash = (hash * 31 + username.charCodeAt(i)) >>> 0;
  }
  return PRESET_AVATARS[hash % PRESET_AVATARS.length].id;
}

function loadAvatarId(username) {
  const fallback = defaultAvatarId(username);
  if (!username) return fallback;
  try {
    const saved = window.localStorage.getItem(AVATAR_PREFIX + username);
    if (PRESET_AVATARS.some((item) => item.id === saved)) return saved;
  } catch {
    // 存储受限时回退默认预设头像。
  }
  return fallback;
}

function AvatarVisual({ avatarId, className }) {
  const preset = PRESET_AVATARS.find((item) => item.id === avatarId) ?? PRESET_AVATARS[0];
  return <span className={className}>{preset.render()}</span>;
}

/** 使用 username 和 roleLabel 展示账号菜单；退出时调用 onSignOut，存储异常回退至默认头像。 */
export function AccountMenu({ username, roleLabel, onSignOut }) {
  const [open, setOpen] = useState(false);
  const [picking, setPicking] = useState(false);
  const [avatarId, setAvatarId] = useState(() => loadAvatarId(username));
  const container = useRef(null);
  const trigger = useRef(null);
  const actions = useRef(null);
  const picker = useRef(null);
  const menuId = useId();

  function dismiss(restoreFocus = false) {
    setOpen(false);
    setPicking(false);
    if (restoreFocus) trigger.current?.focus();
  }

  useEffect(() => {
    setAvatarId(loadAvatarId(username));
    setPicking(false);
  }, [username]);

  useEffect(() => {
    if (picking) picker.current?.querySelector('[aria-pressed="true"]')?.focus();
  }, [picking]);

  useEffect(() => {
    if (!open) return undefined;
    actions.current?.querySelector("button")?.focus();
    function onPointerDown(event) {
      if (!container.current?.contains(event.target)) dismiss();
    }
    function onKeyDown(event) {
      if (event.key === "Escape" && container.current?.contains(event.target)) {
        event.preventDefault();
        dismiss(true);
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  function chooseAvatar(id) {
    setAvatarId(id);
    if (username) {
      try {
        window.localStorage.setItem(AVATAR_PREFIX + username, id);
      } catch {
        // 忽略受限存储异常。
      }
    }
  }

  const displayName = username || "已登录账号";

  return (
    <div className="account-menu" ref={container} onBlur={(event) => {
      if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) dismiss();
    }}>
      <button
        ref={trigger}
        type="button"
        className="avatar-trigger"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={`账号菜单：${displayName}（${roleLabel}）`}
        title={`${displayName} · ${roleLabel}`}
        onClick={() => {
          setOpen((prev) => !prev);
          setPicking(false);
        }}
        onKeyDown={(event) => {
          if (event.key !== "ArrowDown") return;
          event.preventDefault();
          setOpen(true);
          actions.current?.querySelector("button")?.focus();
        }}
      >
        <span aria-hidden="true"><AvatarVisual avatarId={avatarId} className="avatar-circle small" /></span>
        <span className="account-trigger-name">{displayName}</span>
        <svg className="account-chevron" width="16" height="16" viewBox="0 0 24 24" fill="none"
          stroke="currentColor" strokeWidth="2.2" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
      </button>

      {open && (
        <div id={menuId} className="account-popover" role="dialog" aria-label="账号信息与操作">
          <div className="account-popover-head">
            <span className="account-popover-caption">当前标签页账号</span>
            <button
              type="button"
              className="account-close"
              aria-label="关闭账号菜单"
              onClick={() => dismiss(true)}
            >
              ×
            </button>
          </div>

          <div className="account-profile-card">
            <button
              type="button"
              className="avatar-edit-button"
              title="更换预设头像"
              aria-expanded={picking}
              onClick={() => setPicking((prev) => !prev)}
            >
              <AvatarVisual avatarId={avatarId} className="avatar-circle large" />
              <span className="avatar-edit-badge" aria-hidden="true">
                <svg viewBox="0 0 20 20" width="12" height="12">
                  <path d="M13.586 3.586a2 2 0 1 1 2.828 2.828l-8.5 8.5L4 16l1.086-3.914 8.5-8.5z" fill="currentColor" />
                </svg>
              </span>
            </button>
            <div className="account-profile-meta">
              <strong title={displayName}>{displayName}</strong>
              <span className="account-role-pill">{roleLabel}</span>
            </div>
          </div>

          {picking && (
            <div className="avatar-picker" role="region" aria-label="选择预设头像" ref={picker}>
              <div className="avatar-picker-title">选择预设头像</div>
              <div className="avatar-grid">
                {PRESET_AVATARS.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={avatarId === item.id ? "avatar-option selected" : "avatar-option"}
                    aria-label={item.label}
                    aria-pressed={avatarId === item.id}
                    title={item.label}
                    onClick={() => chooseAvatar(item.id)}
                  >
                    <AvatarVisual avatarId={item.id} className="avatar-circle option" />
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="account-actions" ref={actions} onKeyDown={(event) => {
            if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
            event.preventDefault();
            const { firstElementChild, lastElementChild } = event.currentTarget;
            const toEnd = event.key === "End" ||
              (event.key !== "Home" && event.target === firstElementChild);
            (toEnd ? lastElementChild : firstElementChild).focus();
          }}>
            <button
              type="button"
              className="account-action-item"
              aria-expanded={picking}
              onClick={() => setPicking((prev) => !prev)}
            >
              <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
                <path d="M10 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8zm-7 13a7 7 0 0 1 14 0H3z" fill="currentColor" />
              </svg>
              <span>{picking ? "收起预设头像" : "更换预设头像"}</span>
            </button>
            <button
              type="button"
              className="account-action-item danger"
              onClick={() => {
                dismiss();
                onSignOut();
              }}
            >
              <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
                <path d="M3 4.5A1.5 1.5 0 0 1 4.5 3h5a.75.75 0 0 1 0 1.5h-5v11h5a.75.75 0 0 1 0 1.5h-5A1.5 1.5 0 0 1 3 15.5v-11zm9.22 2.22a.75.75 0 0 1 1.06 0l3 3a.75.75 0 0 1 0 1.06l-3 3a.75.75 0 1 1-1.06-1.06l1.72-1.72H8.5a.75.75 0 0 1 0-1.5h5.44l-1.72-1.72a.75.75 0 0 1 0-1.06z" fill="currentColor" />
              </svg>
              <span>退出账号</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
