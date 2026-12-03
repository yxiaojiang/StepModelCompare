# 当前独立审核记录

## STEP-PLAT-015 第 2 轮独立复审 · 2026-12-03

- **分支**：`apple-ui`
- **审核结论**：**`APPROVED`**（第 1 轮全部 2 项 P1 与 1 项 P2 均已彻底修复并验证通过，无新增问题）
- **归档核验**：当前活动区共 2 轮（未超过 3 轮上限），无需提前归档；第 1 轮原文完整保留在下方。

### 问题闭环核验

1. **`PLAT-015-P1-1`（P1 · `RESOLVED`）**：
   - `Platform/frontend/src/PlatformControls.jsx:101-155` 已在 `useEffect` 顶部增加 `if (!active) return undefined;`；离开管理后台时清理逻辑立即 `controller.abort()`、清除 5 秒定时器并移除 `visibilitychange` 监听，不再发起额外请求或残留后台监听。
   - 快照新增 `token` 校验（`snapshot && snapshot.token === token`），切换令牌时立即隐藏旧列表；后台未活动且无本令牌快照时返回 `{ rows: [], error: "", loading: false }`。
2. **`PLAT-015-P1-2`（P1 · `RESOLVED`）**：
   - `Platform/frontend/src/PlatformControls.jsx:109-145` 已将 `try / catch / finally` 完整迁入 `load()` 内部，首次加载、5 秒周期轮询与 `visibilitychange` 恢复统一走 `refresh() -> void load()`，消除未捕获 Promise 拒绝。
   - 取消请求（`signal.aborted`）静默忽略；`401` 统一调用 `onExpired()` 退出；瞬时可重试故障（无状态码 / `429` / `>=500`）保留同令牌上次成功列表避免清空下拉选项；非可重试错误及首次失败正常显示错误。
3. **`PLAT-015-P2-1`（P2 · `RESOLVED`）**：
   - `Platform/frontend/src/Administration.jsx:194-227` 新增 `refreshModelCounts()` 同步递增 `summaryRevision` 与 `enterpriseRevision`，供 `ModelLedger` 的 `onSummaryRefresh` 调用；批量通过/驳回、管理员直传与手动刷新后，顶部总角标与企业下拉徽标同步更新，且刷新期间保留当前令牌快照不闪烁。

### 第 2 轮独立核验记录

- **前端单测与生产构建**：`Platform/frontend` 下独立运行 `npm.cmd test` **8/8 通过**（`208.05ms`）；`npm.cmd run build`（Vite `8.4.0`）成功（41 模块，CSS `35.75 kB`，主 JS `520.95 kB`，保留现有 Vite 500 kB 提示）。
- **后端实测**：本轮后端源码（`api.py`、`test_workflow_api.py`）与第 1 轮一致，沿用第 1 轮本机临时 PostgreSQL 18 + FastAPI ASGI 独立跑通的 7 项企业列表与权限断言；结合执行者本轮临时 PostgreSQL 18.7 上 `pytest -q` 78 项 + 26 子测试通过记录。
- **工程门禁**：`git diff --check` 通过；冻结 `Demo/` 零改动；`PlatformControls.jsx`（210 行）与 `Administration.jsx`（267 行）及全工程手写源码均远低于 1000/1500 行门禁；中文注释完整。

### 证据边界

- 后端验证基于本机临时 PostgreSQL 18 与合成台账记录，Edge/Playwright 7 组浏览器交互场景证据引自执行者 [第 2 轮实施记录](IMPLEMENTATION.md)（本地模拟 API）。真实客户 STEP 样本与目标部署环境验收仍按 [延期项](DEFERRED.md) 跟踪。

---

## STEP-PLAT-015 第 1 轮独立审核 · 2026-12-03

- **分支**：`apple-ui`
- **审核结论**：**`REJECTED`**（发现 2 项 P1 阻断问题、1 项 P2 建议；后端 SQL/权限与下拉徽标样式均已通过验证，修复 `useEnterprises` 生命周期与异常处理后复审）
- **归档核验**：本任务为 `STEP-PLAT-015` 第 1 轮，活动区未超过 3 轮；上轮任务 `STEP-PLAT-014` 已完整归档至 [STEP-PLAT-014 归档](../2026-12-03_STEP-PLAT-014_台账局部翻页与统计动效/INDEX.md)。

### 阻断问题（P0 / P1）

1. **`PLAT-015-P1-1`（P1 · OPEN｜`useEnterprises` 在 `active=false` 时仍发起请求并残留 `visibilitychange` 监听）**
   - **位置**：`Platform/frontend/src/PlatformControls.jsx:101-138`
   - **现象与影响**：当管理员从「管理后台」切回「三维工作台」（`active` 变为 `false`）时，`useEffect` 重新运行，但缺少 `if (!active) return undefined;` 守卫：离开后台瞬间仍会主动调用一次 `load()` 请求 `/admin/enterprises`，且继续绑定 `document.addEventListener("visibilitychange", load)`，导致用户在三维工作台切换浏览器标签页时后台仍会触发企业列表请求；同时快照未比对 `token`。
   - **修复要求**：参考 `Administration.jsx` 中 `useLedgerSummary` 的实现，在 `useEffect` 顶部增加 `if (!active) return undefined;`；在 `snapshot` 中记录并校验 `token`；当 `active=false` 且尚未有快照时返回 `{ rows: [], error: "", loading: false }`，避免后台切走后继续请求或残留监听。

2. **`PLAT-015-P1-2`（P1 · OPEN｜`useEnterprises` 周期轮询与可见性恢复未捕获异常，会触发未处理 Promise 拒绝且漏掉 401 登出）**
   - **位置**：`Platform/frontend/src/PlatformControls.jsx:107-131`
   - **现象与影响**：只有首次 `load().catch(...)` 挂了错误捕获，`window.setInterval(load, 5000)` 与 `document.addEventListener("visibilitychange", load)` 直接调用未包 `try/catch` 的 `async function load()`。当 5 秒周期刷新或切回页面时遇到 `401` 令牌过期、网络异常、`5xx` 错误，或在请求进行中切走视图触发 `controller.abort()`，均会产生未捕获的 Promise Rejection（`UnhandledPromiseRejection`），且 `401` 不会调用 `onExpired()`。
   - **修复要求**：将 `try / catch` 移入 `load()` 内部统一处理：忽略 `signal.aborted`、`failure.status === 401` 时调用 `onExpired()`、可重试瞬时错误（无状态码 / `429` / `>=500`）保留同令牌上次成功列表、其他错误写入 `error`；所有触发点统一调用 `void load()`。

### 非阻断建议（P2）

- **`PLAT-015-P2-1`（P2 · OPEN｜台账审核/上传/手动刷新后，企业下拉待审徽标滞后于顶部总角标）**
  - **位置**：`Platform/frontend/src/Administration.jsx:198-220`
  - **说明**：管理员审核通过/驳回、管理员直传或点击「刷新台账」时，`onSummaryRefresh` 会立刻刷新顶部总待审角标，但未触发 `useEnterprises` 刷新，企业下拉中的待审数字会出现最多 5 秒的短暂不一致。建议在 `onSummaryRefresh` 时同步递增企业刷新版本（或复用同一刷新触发信号），使下拉徽标与顶部总角标实时对齐。

### 已通过的复核项

1. **后端企业接口 SQL、索引与权限隔离（`Platform/backend/app/api.py:161-172`、`tests/test_workflow_api.py:401-406`）**：
   - `GET /api/v1/admin/enterprises` 仍受 `Depends(require_admin)` 保护，新增相关子查询 `SELECT count(models.id) FROM models WHERE models.enterprise_id = enterprises.id AND models.status = 'PENDING'` 可命中复合索引 `ix_models_enterprise_status`，无待审记录的企业稳定返回 `0`，分页 `after_id` 与原有字段完全兼容。
   - 在本机临时 PostgreSQL 18 + FastAPI ASGI 上独立验证 7 组断言：三家企业（`21`、`1`、`0`）`pending_total` 精确返回、三家之和 `22` 与 `/api/v1/admin/models/summary` 的 `pending_total` 一致、`after_id` 游标分页正确、未登录 `401`、企业用户及试用用户越权 `403`，全部通过。
2. **下拉徽标渲染与无障碍语义（`Platform/frontend/src/PlatformControls.jsx:174-186`、`glass.css:194-216`）**：
   - `pending_total` 已被 `api.js` 列入 `int64Fields`，前端 `Number(row.pending_total) || 0` 仅在正数时渲染 `.enterprise-pending-count` 琥珀色徽标，0 或缺省时不渲染；`aria-label` 保留「企业名 · 编码，待审核 N」语义，不支持 `appearance: base-select` 的浏览器退化为带不换行空格的文本选项。

### 独立核验记录

- **后端实测**：`Deploy/venv/Scripts/python.exe -m compileall -q app tests` 通过；本机临时 PostgreSQL 18 + FastAPI ASGI 独立跑通 7 项 `/api/v1/admin/enterprises` 与 `/api/v1/admin/models/summary` 对照断言。
- **前端与工程门禁**：`Platform/frontend` 下 `npm.cmd test` **8/8 通过**（`161.89ms`），`npm.cmd run build` 成功（`246ms`）；`git diff --check` 通过；冻结 `Demo/` 零改动；手写源码行数均低于 1000/1500 行门禁。

### 证据边界

- 后端独立核验基于本机临时 PostgreSQL 18 与合成台账记录；浏览器下拉视觉截图证据引自执行者 [实施记录](IMPLEMENTATION.md)（Edge/Playwright 本地模拟 API）。

---

上一任务见 [STEP-PLAT-014 归档](../2026-12-03_STEP-PLAT-014_台账局部翻页与统计动效/INDEX.md)。
