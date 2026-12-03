# 当前独立审核记录

## STEP-PLAT-016 第 1 轮独立审核 · 2026-12-03

- **分支**：`apple-ui`
- **审核结论**：**`APPROVED`**（企业下拉对齐、折叠态、系统回退、范围切换稳定性、滚动保持与数字滚动均已闭环，无未解 P0/P1 与新增 P2）
- **归档核验**：本任务为 `STEP-PLAT-016` 第 1 轮，活动区未超过 3 轮；上一任务 `STEP-PLAT-015`（第 1–2 轮）已完整归档至 [STEP-PLAT-015 归档](../2026-12-03_STEP-PLAT-015_企业待审核数量徽标/INDEX.md)。

### 重点复核结论

1. **企业下拉选项对齐、折叠态与系统回退（`Platform/frontend/src/PlatformControls.jsx:190-205`、`glass.css:194-218`）**：
   - `glass.css` 移除了 `select option` 上导致三类行（全部企业 / 0 待审 / 正数待审）文字起点错位的 `justify-content: space-between`，交由浏览器原生维持勾选标记与文本左对齐，仅对 `.enterprise-pending-count` 施加 `margin-inline-start: auto; flex: none;` 将正数徽标推至右侧；`.enterprise-select::picker(select)` 使用 `inline-size: anchor-size(width)` 并配合单行省略号，窄屏下长名称不挤压徽标。
   - 折叠态通过 `<button type="button"><selectedcontent className="enterprise-selected-option" /></button>` 与 `.enterprise-selected-option .enterprise-pending-count { display: none; }` 隐藏徽标，仅在展开菜单内显示正数徽标；`0` 与缺省值均不渲染数字。
   - 不支持 `appearance: base-select` 的浏览器忽略 `<selectedcontent>` 并按原生选项渲染，`.enterprise-option-separator`（`\u00a0`）在原生回退下保留名称与数字之间的空格，而在自定义外观下被 `display: none` 隐藏不占布局；`aria-label` 保持完整待审核语义。
2. **范围切换期间的统计、角标与错误稳定性（`Platform/frontend/src/Administration.jsx:34-67,217-220`、`ModelLedger.jsx:278-281`）**：
   - `useLedgerSummary` 切换企业或遇到失败时保留同令牌最近一次成功的 `enterpriseId` 与 `data`，不卸载角标、不闪现破折号；`ModelLedger` 的 `scope` 同步读取 `summary?.enterpriseId`，避免把旧企业数字错误标成新企业名称。
   - 新范围请求失败时通过 `failure: { enterpriseId, revision, message }` 精确绑定当前范围与重试版本，既保留原范围数据又展示「重试统计」入口；切回原范围或点击重试后立即清理错误态，首次加载失败时 `loading` 正确结束不会死等。
3. **滚动位置稳定与 1 秒数字缓出轨道（`Platform/frontend/src/ModelLedger.jsx:269,280-291,313-320,363-365`、`ledger.css:53`、`shell.css:137-172`）**：
   - 管理员台账变更筛选时记录 `table.current?.offsetHeight`，在 `page.loading` 期间以 `blockSize` 保持表格占位且不显示旧范围数据行，避免文档高度骤减导致页面上跳；数据就绪后于 `useLayoutEffect` 立即清零占位高度。
   - `html:has(.administration-stage:not([hidden])) { scrollbar-gutter: stable; }` 在管理后台视图预留滚动条槽位，防止高度变化引发水平抖动。
   - `.tab-count` 将底色固定在外层并由 `[data-zero="true"]` 切换灰/橙色，`.rolling-number-track[data-roll="true"]` 使用 `1s cubic-bezier(0.25, 0.7, 0.35, 1)` 向上滚动并在 `prefers-reduced-motion: reduce` 下禁用动画、隐藏旧值。

### 问题清单

本轮未发现 P0、P1 或新增 P2 问题。

### 独立核验记录

- **前端单测与生产构建**：`Platform/frontend` 下独立运行 `npm.cmd test` **8/8 通过**（`157.88ms`）；`npm.cmd run build`（Vite `8.4.0`）成功（41 模块，CSS `35.99 kB`，主 JS `521.39 kB`，保留既有 Vite 500 kB 提示）。
- **本地部署产物一致性**：逐文件比对 `Platform/frontend/dist/` 与 `Deploy/frontend/` 的 SHA-256（`index.html` 与 4 个 `assets/*` 文件），**5/5 完全一致**。
- **工程门禁**：`git diff --check` 通过；冻结 `Demo/` 零改动；`Platform/` 手写源码均低于 1000/1500 行门禁；新增注释符合全中文规范。

### 证据边界

- 浏览器像素级对齐、键盘导航、原生回退、慢请求滚动几何与 1000 ms 逐帧采样证据引自执行者 [实施与验证](IMPLEMENTATION.md)（Edge 158 + 模拟 API）。Safari / Firefox 实机表现、客户真实 STEP 样本与目标生产环境仍按 [延期项](DEFERRED.md) 验收。

---

上一任务见 [STEP-PLAT-015 两轮归档](../2026-12-03_STEP-PLAT-015_企业待审核数量徽标/INDEX.md)。
