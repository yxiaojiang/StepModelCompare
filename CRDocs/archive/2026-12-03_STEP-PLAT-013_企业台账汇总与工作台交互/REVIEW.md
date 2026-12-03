# 独立代码审核记录

## STEP-PLAT-013 第 1 轮独立审核 · 2026-12-03

- **分支**：`apple-ui`
- **审核结论**：**`APPROVED`**（当前范围闭环，无未解 P0/P1，无新增 P2；正式核销 `PLAT-011-P2-2`）
- **归档核验**：本任务为 `STEP-PLAT-013` 第 1 轮，活动区未超过 3 轮；上轮任务 `STEP-PLAT-012` 已完整归档至 [STEP-PLAT-012 归档](../../../CRDocs/archive/2026-12-03_STEP-PLAT-012_台账与标签页交互调整/INDEX.md)。

### 重点复核结论

1. **企业台账汇总接口与权限边界（`Platform/backend/app/api.py:197-211`、`tests/test_workflow_api.py:383-416`）**：
   - `GET /api/v1/admin/models/summary` 强制挂载 `Depends(require_admin)`，复用 `visible_model_query(actor, target_enterprise_id=enterprise_id)` 与 `OptionalQueryId`（`1..2^63-1`），通过单条 PostgreSQL 聚合 SQL（`COUNT(...) FILTER (WHERE ...)` + `COALESCE(SUM(selected_count), 0)`）汇总全部企业或指定企业的模型总数、待审核数、已入库数和历史选中次数；空范围返回四项均为 `0`，无数据库结构变更。
   - 独立在临时本机 PostgreSQL 18 + FastAPI ASGI 上写入 108 条跨 2 企业五态合成记录复测 9 组场景：全部企业（`108/22/22/5586`）、单企业叠加 `after_id=100&limit=30&status=PENDING` 分页筛选不受影响（`105/21/21/5565`）、第二企业（`3/1/1/21`）、空范围 `2^63-1`（`0/0/0/0`）、未登录 `401`、企业用户与试用用户越权 `403`、`enterprise_id=0` 及 `2^63` 越界 `422`，全部通过。
2. **台账汇总指标、角标同步与取消竞态（`Platform/frontend/src/ModelLedger.jsx`、`Administration.jsx`、`api.js`、`ledger.css`）**：
   - `api.js` 将四个汇总字段加入 `int64Fields`，前端以十进制原文保留精度并经 `Intl.NumberFormat` 格式化；普通企业台账（`admin=false`）不请求管理汇总接口。
   - `useLedgerSummary` 仅依赖 `enterpriseId` 与 `summaryRevision`，分页、状态和文本筛选不改变汇总口径；刷新台账、批量上传和审核提交后同步刷新汇总。切换企业通过 `AbortController` 取消在途请求并校验 `snapshot` 版本防止旧响应覆盖；失败时隐藏陈旧数值与角标并展示独立错误提示与「重试统计」按钮。
   - 延期项 **`PLAT-011-P2-2`（模型台账的全库汇总）** 验收条件（超 100 条记录、全企/单企汇总、与分页筛选独立、管理员权限边界）已全部满足，正式核销标记为 **`RESOLVED`**，并从 [DEFERRED.md](DEFERRED.md) 移除。
3. **三维视口扩展与响应式布局（`Platform/frontend/src/glass.css`、`workbench.css`、`shell.css`、`Workbench.jsx`）**：
   - 共享画布 `--canvas-width` 由 `1500px` 扩至 `1760px`，左栏收窄为 `clamp(280px, 20vw, 330px)`，主视口高度增至 `clamp(440px, calc(100svh - 284px), 1200px)`，工作台上下内边距收紧为 `24px 16px`，同时保留 `<= 960px` / `<= 760px` / `<= 720px` 窄屏回退与纵向布局。
4. **管理后台首屏统一加载与异常回退（`Platform/frontend/src/Workbench.jsx`、`Administration.jsx`、`PlatformControls.jsx`、`RulesPage.jsx`、`Registration.jsx`、`shell.css`）**：
   - 切换「管理后台」时优先更新选中态，通过 `startTransition` 延后后台首次挂载并立即展示 `AdministrationLoading`（遵守 `prefers-reduced-motion: reduce`）；`Administration` 等待企业选项与当前活动子页（含台账列表与汇总、或规则/企业/邀请码/注册设置/审计日志）均结束请求后再统一显示，避免半渲染抖动。
   - 任意首屏请求失败（非 401）均会结束 `loading` 并显示对应错误反馈，不存在死循环转圈；401 触发 `signOut` 并重置 `adminReady`；已打开后台保留挂载态，后续往返切换无需重复等待首屏。

### 问题清单

本轮未发现 P0、P1 或新增 P2 问题。

### 独立核验记录

- **前端单测与生产构建**：`Platform/frontend` 下独立运行 `npm.cmd test` **8/8 通过**（`166.87ms`）；`npm.cmd run build`（Vite `8.4.0`）成功（41 模块，CSS `34.00 kB`，主 JS `518.51 kB`，保留现有 Vite 500 kB 提示）。
- **后端语法、核心测试与 PostgreSQL 18 实测**：
  - `Deploy/venv/Scripts/python.exe -m compileall -q app tests` 通过（exit 0）。
  - 独立启动本机临时 PostgreSQL 18 实例，运行 `unittest discover` 核心后端与数据库测试 **49/49 通过**（含 `test_database.py` 真实 PostgreSQL 并发/迁移/版本切换与 OCCT 几何用例；`test_http`/`test_stage3_first_slice`/`test_workflow_api` 因部署虚拟环境未装 `httpx` 跳过导入）。
  - 针对本轮新增接口，直接在上述临时 PostgreSQL 18 + FastAPI ASGI 上独立执行 9 项断言（108 条五态合成记录、全企/单企/空范围、分页筛选独立性、401/403/422 边界）全部通过；执行者完整 `pytest` 78 项 + 26 子测试记录与上述实测一致。
- **工程门禁**：`git diff --check` 通过；冻结 `Demo/` 零变更；手写源码最大单文件为 `Platform/backend/tests/test_workflow_api.py`（825 行），全部低于 1000/1500 行门禁；全中文注释规范符合 `.claude/Rules.md`。

### 证据边界

- 后端独立核验基于本机临时 PostgreSQL 18 与合成台账记录，Edge 158 视口像素与首屏转圈耗时实测数据引自执行者 [实施与自测](IMPLEMENTATION.md)（本地 Mock API）。目标部署环境、跨进程压测与客户真实 STEP 样本验收仍按 [DEFERRED.md](DEFERRED.md) 跟踪。

---

上一任务见 [STEP-PLAT-012 归档](../../../CRDocs/archive/2026-12-03_STEP-PLAT-012_台账与标签页交互调整/INDEX.md)。

