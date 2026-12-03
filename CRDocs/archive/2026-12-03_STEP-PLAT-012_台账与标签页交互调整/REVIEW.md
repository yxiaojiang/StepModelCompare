# 独立代码审核记录

## STEP-PLAT-012 第 1 轮独立审核 · 2026-12-03

- **分支**：`apple-ui`
- **审核结论**：**`APPROVED`**（当前范围闭环且无未解 P0/P1；记录 1 项 P2 基线口径提示并登记至 [DEFERRED.md](DEFERRED.md)）
- **归档核验**：上一任务 `STEP-PLAT-011`（第 1–2 轮）已完整归档至 [STEP-PLAT-011 归档](../2026-12-03_STEP-PLAT-011_液态玻璃前端改造/INDEX.md)，`CRDocs/archive/INDEX.md` 与 `CRDocs/DEFERRED.md` 链接准确。

### 重点复核结论

1. **后端接口权限与向后兼容（`Platform/backend/app/api.py`）**：
   - `admin_models` 新增 `limit: LedgerLimit = 100`（范围 `1..100`）与 `model_ids: LedgerModelIds = None`（单项 `1..2^63-1`，最多 100 项），默认行为与旧接口完全一致，且仍受 `Depends(require_admin)` 和 `visible_model_query` 守卫，`_read_feature_rows` 继续剥离 `glb_cache_key`。
   - `enterprise_models` 仅新增 `limit: LedgerLimit = 100`，继续强制校验 `actor.role in ("ENT_ADMIN", "ENT_USER")` 且按 `actor.enterprise_id` 隔离，不暴露跨企业 `model_ids` 查询。无数据库结构变更。
   - `test_stage3_first_slice.py` 将写死的 `212/213` 秒改为按 `Settings().reaper_ttl` 计算过期时点，测试语义不变且消除了配置偏移导致的脆弱性。
2. **30 条分页与游标预读（`Platform/frontend/src/PlatformControls.jsx`、`ModelLedger.jsx`）**：
   - `usePage` 在 `size < 100`（台账传 `30`）时发送 `limit=31`（多取 1 条判断 `hasNext`），展示 `records.slice(0, 30)`，翻页游标 `rows.at(-1).id` 严格取第 30 条可见记录；未传 `size` 的其他管理接口不发送 `limit`，保持完全兼容。
   - 61 条样本实测：第 1 页请求 `after_id=0&limit=31` 展示 30 条、第 2 页 `after_id=10030&limit=31` 展示 30 条、第 3 页 `after_id=10060&limit=31` 展示 1 条且禁用「下一页」；筛选为恰好 30 条的 `APPROVED` 时重置第 1 页并正确禁用「下一页」。
3. **即时筛选与审核回执补查（`Platform/frontend/src/ModelLedger.jsx`、`api.js`）**：
   - 状态与企业下拉 `onChange` 仅合并已提交的 `page.filters` 并重置第 1 页、清空勾选，不会把未提交的无效文本条件误发后端。
   - `ReviewBatch` 在台账就绪后，对仍处于 `INDEXING` 且未出现在当前页的已审核模型调用 `GET /api/v1/admin/models?model_ids=...` 补查（`platformRequest` 已支持数组参数重复拼接）；实测在 `status=PENDING` 筛选下通过 `#10031` 后，尽管表格已筛除该项，回执仍通过 `GET /api/v1/admin/models?model_ids=10031` 同步更新为 `模型 #10031 · 已入库`；补查异常保留可重试提示且不影响同页已有记录的状态更新。
4. **刷新恢复标签页与越权回退（`Platform/frontend/src/Workbench.jsx`、`Administration.jsx`）**：
   - 主标签 `view` 与后台子标签 `adminTab` 存入单标签页 `sessionStorage`（`saveTabSession` 保留原 `expires_at`，不会变相续期令牌）；刷新初始化时经 `navigationFor(session?.role)` 与有效 `tabs` 白名单校验，非法或越权值自动回退至默认入口，登出或过期后清理。
   - 实测 `sysadmin` 切至「管理后台 -> 规则配置」刷新后原位恢复；`entadmin` 切至「模型上传与台账」刷新后原位恢复。

### 非阻断跟踪项

- **`PLAT-012-P2-1`（P2 · DEFERRED｜移除工作台顶部工程边界提示条后的基线口径对齐）**
  - **位置**：`Platform/frontend/src/Workbench.jsx:275-282`、`Platform/frontend/src/shell.css:50-68`
  - **说明**：本轮按用户最新明确指令（图四）移除顶部 `.boundary` 提示条，遵循 `.claude/Rules.md`「用户最新明确指令优先」，不阻断合并；但当前工作台已无任何可见的工程边界免责声明，与 `STEP-SIM-004` 原基线存在偏差。已登记至 [DEFERRED.md](DEFERRED.md)，后续对客正式交付前确认是否以轻量页脚提示补回或同步更新 `PlanDocs/DECISIONS.md` 口径。

### 独立核验记录

- **前端单测与构建**：`Platform/frontend` 下独立运行 `npm.cmd test`（Node `v24.18.0`）**8/8 通过**（`157.15ms`）；`npm.cmd run build`（Vite `8.4.0`）成功（41 模块，CSS `33.06 kB`，主 JS `516.47 kB`，保留 Vite 500 kB 提示）。
- **后端语法与门禁**：`python -m compileall -q Platform/backend/app Platform/backend/tests` 通过（exit 0）；`git diff --check` 无空白错误；`git status --porcelain -- Demo` 无输出（冻结 `Demo/` 零触碰）；扫描 `Platform/` 手写源码，最大单文件为 `test_workflow_api.py`（790 行），全部低于 1000/1500 行门禁。
- **浏览器实测**：本机回环服务（`http://127.0.0.1:49256`）托管最新 `Platform/frontend/dist/` 生产构建 + 61 条 Mock API，经内建 Chromium WebView 实测 1600×1000 下的 30/30/1 分页、恰好 30 条末页禁翻、状态即时筛选、`PENDING` 筛除后的 `model_ids` 回执补查、`sysadmin`/`entadmin` 刷新恢复标签页及工作台无顶部提示条，全部通过并核对服务端请求日志。

### 证据边界

- 独立浏览器实测基于本机回环生产构建与 Mock API；本次独立审核环境系统 Python（`C:\Python313\python.exe`）未安装 `pytest`，后端 77 项 + 22 子测试及临时 PostgreSQL 18.7 运行结果引自执行者自测记录，审核者独立完成了后端源码/权限/参数契约逐行审查与 `compileall` 语法验证。真实部署环境、PostgreSQL 并发与客户真实 STEP 样本验收仍按 [DEFERRED.md](DEFERRED.md) 跟踪。

---

上一任务见 [STEP-PLAT-011 归档](../2026-12-03_STEP-PLAT-011_液态玻璃前端改造/INDEX.md) 及 [归档总索引](../INDEX.md)。
