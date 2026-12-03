# 独立代码审核记录

## STEP-PLAT-011 第 2 轮独立复审 · 2026-12-03

- **分支**：`apple-ui`（含已跟踪改动与 5 个未跟踪新增前端文件）
- **审核结论**：**`APPROVED`**（第 1 轮唯一 P1 阻断项与 1 项 P2 建议均已修复并复测闭环，剩余 1 项依赖后端接口的 P2 已按规则登记至 [DEFERRED.md](DEFERRED.md)，当前范围无未解 P0/P1）
- **基线参照**：[apple-a1-liquid-glass.html](../../../Docs/ui-prototypes/apple-a1-liquid-glass.html)、`.claude/Rules.md`、`CRDocs/README.md`

### 第 1 轮问题复核结论

| 问题 ID | 等级 | 状态 | 复核结论与证据 |
| --- | --- | --- | --- |
| `PLAT-011-P1-1` | P1 | **`RESOLVED`** | [shell.css](../../../Platform/frontend/src/shell.css) 已为 `.topbar` 设置 `z-index: 2`（第 18 行）、为 `.boundary` 设置 `position: relative; z-index: 1`（第 54–55 行）。在 1600×1000 与 390×844 两个视口的默认「三维对比工作台」实测展开 `.account-popover`，菜单完全浮于 `.boundary` 之上无遮挡，直接点击重叠区内的头像编辑按钮、切换预设头像（`星夜灯塔`）、点击关闭按钮 `×` 以及滚动后按 `Escape` 恢复触发器焦点均通过。 |
| `PLAT-011-P2-1` | P2 | **`RESOLVED`** | [shell.css](../../../Platform/frontend/src/shell.css) 在 `@media (max-width: 760px)`（第 291–305 行）收紧了 `.topbar` 与 `.boundary` 的间距与内边距。390×844 实测 `.topbar-wrap` 吸顶高度由 `235.06px` 降至 `208.89px`（`.topbar` `120px` + `.boundary` `78.89px`），保留完整提示文案、常驻吸顶与无横向溢出（`body` 宽 `375px`）。 |
| `PLAT-011-P2-2` | P2 | **`DEFERRED`** | 台账顶部 KPI 与待审角标维持当前页（单页最多 100 条）口径并在界面如实标明；全库汇总需后端新增聚合接口支持，已按规则登记至 [DEFERRED.md](DEFERRED.md)，不阻断本轮前端切片闭环。 |

### 第 2 轮独立复核证据

- **工程门禁**：
  - `npm.cmd test`（`Platform/frontend`，Node `v24.18.0`）：**8/8 通过**（耗时 `164.88ms`）。
  - `npm.cmd run build`（`Platform/frontend`，Vite `8.4.0`）：构建成功（41 模块，CSS `33.51 kB` / gzip `8.00 kB`，主 JS `515.82 kB` / gzip `150.67 kB`，Vite 500 kB chunk 提示非阻断）。
  - `git diff --check` 与 5 个新增未跟踪文件（`FileDrop.jsx`、`GlassTabs.jsx`、`glass.css`、`ledger.css`、`shell.css`）`git diff --no-index --check -- NUL <路径>` 均通过；`git status --porcelain -- Demo Platform/backend` 无输出，冻结目录 `Demo/` 与后端零改动。
  - 行数门禁：`shell.css` 为 311 行，前端手写源码最大文件仍为 `AccountMenu.jsx`（418 行），远低于 1000 行预警与 1500 行硬上限。
- **浏览器复测**：
  - 本机回环服务（`http://127.0.0.1:49255`）托管第 2 轮最新 `Platform/frontend/dist/` 生产构建产物 + Mock API，使用内建 Chromium WebView 复测 `sysadmin` 默认「三维对比工作台」：1600×1000（`.topbar` `76px`、`.topbar-wrap` `159.25px`）与 390×844（`.topbar-wrap` `208.89px`）均验证账号菜单无遮挡、头像编辑与关闭按钮直点可用、滚动后提示条保持吸顶、Escape 恢复焦点。

### 证据边界

- 本轮 `APPROVED` 仅代表 `STEP-PLAT-011` 前端液态玻璃改版范围在单测、生产构建与本地回环 Mock API + 只读 `Demo/` GLB 夹具下审核通过；**不等同于**真实后端联调、真实 PostgreSQL 并发、客户真实 STEP 样本或目标部署环境验收（继续由 [DEFERRED.md](DEFERRED.md) 跟踪）。

---

## STEP-PLAT-011 第 1 轮独立审核 · 2026-12-02

- **分支**：`apple-ui`（含已跟踪改动与 5 个未跟踪新增前端文件）
- **审核结论**：**`REJECTED`**（存在 1 项未解决 P1 阻断问题，另有 2 项 P2 非阻断建议）
- **基线参照**：[apple-a1-liquid-glass.html](../../../Docs/ui-prototypes/apple-a1-liquid-glass.html)、`.claude/Rules.md`、`CRDocs/README.md`

### 问题清单

#### 1. `PLAT-011-P1-1`（P1 · OPEN｜工作台视图下工程边界提示条遮挡账号悬浮菜单上半部分）

- **位置**：`Platform/frontend/src/shell.css:15-35, 51-64, 195-209`；`Platform/frontend/src/Workbench.jsx:252-282`
- **复现条件**：
  1. 登录任意账号（实测使用 `sysadmin`），停留在默认「三维对比工作台」视图（此时 `.topbar-wrap` 内同时渲染 `<header class="topbar">` 与 `<div class="boundary">`）。
  2. 在桌面 1600×1000（或窄屏 390×844）视口下点击右上角 `.avatar-trigger` 展开账号菜单（`.account-popover`）。
- **现象与根因**：
  `.topbar` 设置了 `position: relative; isolation: isolate;` 但未设置 `z-index`，将 `.account-popover` 封闭在 `.topbar` 的独立层叠上下文中；而其后的兄弟元素 `.boundary` 设置了 `backdrop-filter: blur(20px)`，按 DOM 顺序形成后绘制的独立层叠上下文。实测在 1600×1000 视口下，`.boundary`（`y=118.00..174.85`）直接绘制在 `.account-popover`（`y=86.87..320.07`）上方，遮挡了菜单顶部的「当前标签页账号」、关闭按钮 `×`、头像编辑按钮（DOM 交互检测标记 `[occluded]`）及用户名。切换到不含 `.boundary` 的「管理后台」视图时，菜单则正常浮于内容之上。
- **影响**：
  「三维对比工作台」是所有登录角色的默认主视图，账号菜单展开后头部与头像编辑入口被遮挡且无法直接点击，属于阻断性的视觉与交互回归缺陷。
- **修复建议**：
  在 `Platform/frontend/src/shell.css` 中为 `.topbar` 显式设置高于 `.boundary` 的 `z-index`（例如 `.topbar { z-index: 2; }`，并为 `.boundary` 设置 `position: relative; z-index: 1;`），确保 `.topbar` 及其内部 `.account-popover` 始终位于 `.boundary` 之上；修复后在工作台视图桌面与窄屏下复测确认无遮挡。

#### 2. `PLAT-011-P2-1`（P2 · OPEN｜390px 窄屏工作台吸顶头栏加工程边界提示占高偏大）

- **位置**：`Platform/frontend/src/shell.css:7-14, 51-65, 284-297`
- **复现条件**：登录 `sysadmin`，将视口调至 `390×844` 并停留在「三维对比工作台」视图。
- **现象与影响**：实测 `.topbar-wrap` 吸顶总高度达 `235.06px`（两行 `.topbar` `126px` + `.boundary` `91.06px` + 间距 `18px`），约占 844px 视口高度的 28%；虽然无横向溢出，但在较矮的窄屏/横屏设备上会压缩下方上传与三维预览可见区。
- **修复建议**：后续优化时可在 `@media (max-width: 760px)` 适当收紧 `.boundary` 的 `margin-top` 与内边距，或在窄屏下保持首屏可见的同时降低吸顶高度。

#### 3. `PLAT-011-P2-2`（P2 · OPEN｜台账顶部 KPI 与待审角标为当前页统计口径）

- **位置**：`Platform/frontend/src/ModelLedger.jsx:20-52, 215-221`；`Platform/frontend/src/Administration.jsx:148-154`
- **说明与影响**：当前 4 张指标卡与「模型与审核」角标按当前页记录（单页最多 100 条）实时计算，界面文案已诚实标明「当前页」，未误导为全库聚合；但台账超过 100 条翻页时，无法直接看到全库待审总数。当前前端改动范围不涉及后端接口扩展，不阻断本轮，待后续后端提供汇总字段后再升级即可。

### 独立核验记录

#### 1. 工程与静态门禁
- **`npm.cmd test`（`Platform/frontend`，Node `v24.18.0`）**：8/8 全部通过（耗时 `173.8ms`），覆盖行主序刚体矩阵与叠加门禁、`int64` 编号传输、公开注册与开关 API 契约、单标签页 24h 会话隔离、D1–D7 权重校验、四角色导航门禁及批量审核载荷。
- **`npm.cmd run build`（`Platform/frontend`，Vite `8.4.0`）**：构建成功，转换 41 个模块；主 JS `515.82 kB`（gzip `150.68 kB`），CSS `33.43 kB`（gzip `7.99 kB`），有 Vite 500 kB chunk 提示（非阻断）。
- **空白与差异范围检查**：仓库根目录 `git diff --check` 通过；5 个新增未跟踪文件（`FileDrop.jsx`、`GlassTabs.jsx`、`glass.css`、`ledger.css`、`shell.css`）逐一执行 `git diff --no-index --check -- NUL <路径>` 均无空白或换行错误；`git status --porcelain -- Demo Platform/backend` 无输出，冻结目录 `Demo/` 与后端代码零触碰，无新增第三方依赖。
- **行数门禁与中文注释**：扫描 `Platform/frontend/src/` 与 `index.html` 全部手写源码，最大单文件为 `AccountMenu.jsx`（418 行），全部低于 1000 行预警与 1500 行硬上限；新增及修改文件均具备中文模块/函数注释。

#### 2. 视觉、交互与业务回归实测
- **基线尺寸（1600×1000，100% 缩放）**：实测 `.topbar` 高度 `76px`、`.topbar-wrap` 与 `.page` 宽度 `1500px`、`.header-button`/`.primary-button` 高度 `46px`；源码核对 `html` 为 `16px`、`body` 为 `1rem / 1.55`、`--control-height: 46px`。
- **访客与四角色权限**：实测访客仅见「三维对比工作台」与「登录」；`SYS_ADMIN` 见工作台与管理后台 6 子页；`ENT_ADMIN` / `ENT_USER` 仅见工作台与「模型上传与台账」（且台账无企业下拉与批审栏）；`TRIAL_USER` 仅见工作台与「绑定企业」。
- **三维工作台与业务链路**：实测上传 `sample-query.stp` -> 异步轮询 `QUEUED` / `RUNNING` -> `DONE`；加载 2 路 GLB（`Demo/src/web/development/DEV-BASE.glb` 与 `DEV-HOLE.glb` 只读夹具），Three.js WebGL 渲染深青与琥珀双模型且无 `.render-error`；可靠候选 `PLATE-001` 支持并排/叠加切换及查询件/候选件显隐勾选，D1–D7 分项弹窗完整展示 D5（RMS/P95/最大）与 D3 单方缺失提示；点击待复核项 `SYM-PLATE-02`（`SYMMETRY_AMBIGUITY`）时触发 `/select` 回传并禁用「叠加」按钮、显示「此候选待复核，仅支持并排查看。」；向下滚动 300px 时 `.boundary` 保持吸顶可见。
- **管理后台与台账**：实测两级液态玻璃滑动胶囊切换、4 张 KPI 卡、5 态徽章（`APPROVED`/`PENDING`/`INDEXING`/`PARSE_FAILED`/`REJECTED`）、MD5 点击复制提示、特征摘要顶层浮层（包围盒/原始面数/语义 PMI 及可展开完整 JSON）、状态筛选 + 批量审核 JSON、管理员直传（`POST /api/v1/models/batch-upload?enterprise_id=1001` 携带 `files[]`）、以及切换 5 个子页后「规则配置」表单草稿保留，全部通过。
- **窄屏（390×844）**：工作台与管理后台均无页面级横向溢出（`body` 宽 `375px`），管理后台二级导航与台账表格可在各自容器内独立横向滚动。
- **静态核验项**：`glass.css:182-196` 原生 `<select>` `base-select` 渐进增强、`glass.css:227-229` 与 `workbench.css:102-105` 的 `prefers-reduced-motion: reduce` 动效关闭、以及 `Registration.jsx` 图形验证码注册与管理员开关逻辑均与设计及单测一致。

### 证据边界

- 本轮独立浏览器实测基于本机回环服务（`http://127.0.0.1:49255`）托管 `Platform/frontend/dist/` 生产构建产物，配合自建 Mock API 与只读 `Demo/` GLB 夹具（`DEV-BASE.glb` / `DEV-HOLE.glb`），经内建 Chromium WebView 实测完成；**不等同于**真实后端联调、真实 PostgreSQL 并发、客户真实 STEP 样本或目标部署环境验收（仍由 [DEFERRED.md](DEFERRED.md) 跟踪）。
- 内建 WebView 沙箱限制：无法调用 `page.evaluate` / `document.fonts` / `page.emulateMedia`，因此 Google Fonts 在离线/不同 Windows 环境的实际字体回退与系统 `prefers-reduced-motion` 运行态由源码静态核验覆盖；另外点击「注册试用账号」触发验证码图形时受安全策略自动中止，注册流程由源码审查与 `npm test` API 契约测试覆盖。

---

历史审核记录见 [STEP-PLAT-010 第 1 轮](../2026-11-28_STEP-PLAT-010_客户端SDK与本地仿真部署/INDEX.md) 及 [归档总索引](../INDEX.md)。
