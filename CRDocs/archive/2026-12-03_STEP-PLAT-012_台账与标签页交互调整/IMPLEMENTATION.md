# 执行者实施与自测交接记录

## STEP-PLAT-012 第 1 轮 · 2026-12-03

分支 `apple-ui`。范围为用户提出的台账筛选、审核状态同步、分页、标签页恢复和工作台提示条变更。

### 实施

- [ModelLedger.jsx](../../../Platform/frontend/src/ModelLedger.jsx) 的状态和企业下拉选中即应用，回到第 1 页并清空勾选。文本输入以「筛选」按钮提交，切换下拉时沿用已提交的文本条件。
- 审核接口返回的是提交时的状态。台账加载完成后，回执用同页记录更新已入库及解析失败状态。对筛选或翻页后本页看不到的模型，按编号批量查找；查询失败可用「刷新台账」重试。
- [PlatformControls.jsx](../../../Platform/frontend/src/PlatformControls.jsx) 每次向模型台账请求最多 31 条，展示前 30 条。第 31 条用来判定下一页，游标取第 30 条的编号。恰好 30 条时禁用「下一页」。
- [api.py](../../../Platform/backend/app/api.py) 为两类台账添加可选 `limit`，默认仍为 100；管理员台账支持重复 `model_ids` 参数，复用管理员权限和可见性查询。无数据库迁移。
- [Workbench.jsx](../../../Platform/frontend/src/Workbench.jsx) 及 [Administration.jsx](../../../Platform/frontend/src/Administration.jsx) 通过现有单标签页会话保存主标签和后台子标签。刷新时校验角色和标签 ID，退出或过期后按默认入口初始化。
- 按用户的图四移除工作台顶部工程边界提示条，清理其样式并缩小滚动预留区域。
- 后端全量自测发现试用配额旧用例写死 212 秒作为过期时点，基线 `011e843` 可独立复现。用例改为按配置计算过期时点，仍验证到期回收和迟到提交拦截。

### 自测

- `npm.cmd test` 8/8 通过。`npm.cmd run build` 成功，Vite 8.4.0 保留主包超过 500 kB 的提示。
- Windows Edge 158.0.4370.45 在 1600 × 1000 和 390 × 844 运行本机生产预览与 Mock API。通过 61 条跨页用例、恰好 30 条末页、状态和企业即时组合筛选、未提交无效文本、审核成功与解析失败、筛除后的回执补查及错误重试、管理后台子标签刷新、企业台账刷新及越权标签回退。工作台桌面和窄屏均无顶部提示条，窄屏无页面级横向溢出。
- 独立临时 PostgreSQL 18.7 上的 `pytest -q tests/test_workflow_api.py -k admin_ledger_and_batch_review` 通过。覆盖两个台账的条数参数、管理员精确编号查询、后续游标、参数越界及权限守卫。
- 同一临时 PostgreSQL 集群上重跑 `pytest -q`，77 项、22 个子测试通过，耗时 166.15 秒。
- Python `compileall -q app tests`、`git diff --check` 及 Platform 手写源码行数门禁通过。最大文件为 `test_workflow_api.py`（790 行）。

### 证据边界

- 浏览器交互通过 Mock API 自测，接口通过本机临时 PostgreSQL 与 ASGI 自测。目标部署、客户 STEP 样本和现有部署实例仍待对应环境验证。
