# 当前独立审核记录

## STEP-PLAT-014 第 1 轮独立审核 · 2026-12-03

- **分支**：`apple-ui`
- **审核结论**：**`APPROVED`**（`Platform/frontend` 范围内功能闭环，无未解 P0/P1 与新增 P2）
- **归档核验**：本任务为 `STEP-PLAT-014` 第 1 轮，活动区未超过 3 轮；上一平台任务 `STEP-PLAT-013` 已完整归档至 [STEP-PLAT-013 归档](../2026-12-03_STEP-PLAT-013_企业台账汇总与工作台交互/INDEX.md)。

### 重点复核结论

1. **台账局部翻页与滚动位置保持（`Platform/frontend/src/PlatformControls.jsx:23-67,128-140`、`ModelLedger.jsx:266-392`、`ledger.css:86-87`）**：
   - `usePage` 新增 `retainRows` 参数，仅在同路径、同令牌、同筛选条件（`sameQuery`）翻页或刷新时保留旧行；切换筛选条件会重建 `filters` 对象引用并清空旧行、重置 `hasPaged` 和页码。
   - 翻页期间禁用「上一页」「下一页」、表头全选、逐行复选框与审核提交，防止对陈旧行发起误操作；`Pagination` 的 `inlineLoading` 将「正在加载…」内联替换页码文本，避免分页区高度跳动。
   - 表格容器设置 `overflow-anchor: none` 并在 `hasPaged || page.hasNext` 时锁定高度 `min(620px, 72vh)`，翻页至短末页时浏览器窗口不会向上跳动；新页就绪后通过 `useLayoutEffect` 仅重置 `table.current.scrollTop = 0`。
2. **管理后台 5 秒汇总轮询与作用域隔离（`Platform/frontend/src/Administration.jsx:17-58,190-226`、`Workbench.jsx:304`）**：
   - `useLedgerSummary` 上移至 `Administration`，首次直接打开「审计日志」等非台账子页时仍可获取「模型与审核」待审角标；企业普通/企业管理员台账（`admin=false`）不挂载该轮询。
   - 轮询严格受 `active={currentView === id}` 与 `document.hidden` 门禁控制：离开管理后台时清理定时器并 `AbortController.abort()` 取消在途请求；隐藏标签页时跳过请求，恢复可见时通过 `visibilitychange` 立即补查；同周期存在在途请求（`pending`）时不重入。
   - 切换企业范围会中断旧请求并按 `token + enterpriseId` 校验快照，杜绝旧响应覆盖新企业；瞬时网络错误、`429` 或 `>=500` 保留当前企业上次成功结果等待下周期恢复，非可重试错误展示错误提示与「重试统计」按钮，`401` 触发 `onExpired` 退出。
3. **数字滚动动效与角标配色（`Platform/frontend/src/PlatformControls.jsx:142-158`、`ModelLedger.jsx:37`、`ledger.css:35-58`、`shell.css:137-158`）**：
   - `RollingNumber` 仅在 `value` 变化且 `animate` 为真时触发向上滚动（`cubic-bezier(0.16, 1, 0.3, 1)`），同值轮询不重播；读屏经 `.rolling-number-label` 仅读取当前值，动画轨道带 `aria-hidden="true"`。
   - 角标中旧值与新值各自携带 `data-zero` 背景色（`0` 为灰底 `#e1e6ed`，正数为橙色渐变），在 `0↔正数` 过渡期间颜色随对应数字同步滚动；`@media (prefers-reduced-motion: reduce)` 下关闭动画并隐藏旧值。
4. **悬浮玻璃顶栏可读性（`Platform/frontend/src/shell.css:26-52`）**：
   - 顶栏磨砂层独立绘制在 `.topbar::before`（`z-index: -1`），不支持 `backdrop-filter` 时回退至高不透明度 `rgba(246, 250, 255, 0.92)`，支持时启用轻模糊 `blur(8px) saturate(155%)` 与高光描边，`prefers-reduced-transparency: reduce` 下回退至纯色 `#f6f9ff`，前景文字与控件保持清晰。

### 问题清单

本轮未发现 P0、P1 或新增 P2 问题。

### 独立核验记录

- **前端单测与生产构建**：`Platform/frontend` 下独立运行 `npm.cmd test` **8/8 通过**（`161.44ms`）；`npm.cmd run build`（Vite `8.4.0`）成功（41 模块，CSS `35.34 kB`，主 JS `520.18 kB`，保留现有 Vite 500 kB 提示）。
- **本地部署产物核对**：逐文件比对 `Platform/frontend/dist/` 与 `Deploy/frontend/` 的 SHA-256（`index.html` 与 4 个 `assets/*` 文件），**5/5 完全一致**。
- **工程门禁**：`git diff --check -- Platform/ CRDocs/ .claude/` 通过；冻结 `Demo/` 零改动；扫描 `Platform/` 手写源码，最大单文件为 `Platform/backend/tests/test_workflow_api.py`（825 行），全部低于 1000/1500 行门禁；新增注释与 Docstring 均符合全中文规范。

### 证据边界与工作区提示

- 浏览器无头交互（翻页滚动保持、5 秒轮询、0↔正数帧采样、390 px 窄屏）证据引自执行者 [实施记录](IMPLEMENTATION.md)（Edge + 本地 API 夹具），未在 Safari、真实客户数据或目标生产环境实测。
- **工作区顺带提示**：当前工作区同时包含 `STEP-TOOLS-001`（`deploy.pyw`、`Tools/Scripts/DeployActions.py` 及部署/操作帮助文档等）的未提交改动，不属于本次 `STEP-PLAT-014` 前端审核范围，提交前请按任务边界分别确认或独立审核。

---

上一平台任务见 [STEP-PLAT-013 归档](../2026-12-03_STEP-PLAT-013_企业台账汇总与工作台交互/INDEX.md)。
