# 当前执行交接记录

## STEP-PLAT-015 第 2 轮整改送审 · 2026-12-03

### 整改内容

- **`PLAT-015-P1-1`**　`Platform/frontend/src/PlatformControls.jsx` 中的 `useEnterprises` 仅在管理后台活动时启动。切走时撤销请求、定时器和可见性监听。快照按令牌读取，切换令牌后立即隐藏旧列表；后台未活动且无本令牌快照时，返回空列表和非加载状态。
- **`PLAT-015-P1-2`**　首次加载、5 秒轮询和标签页恢复走同一异常处理。取消请求后忽略结果与错误，`401` 调用 `onExpired`，网络故障、`429` 和 `5xx` 保留同令牌上次成功的列表；其他错误显示在后台。分页全部成功后才替换快照。
- **`PLAT-015-P2-1`**　`Platform/frontend/src/Administration.jsx` 复用台账现有的刷新回调。审核通过、驳回、管理员直传和手动刷新都会触发台账汇总及企业选项的重新查询。刷新期间继续使用同令牌的快照。

### 验证

- `Platform/frontend` 下 `npm.cmd test` 通过 8 项。`npm.cmd run build` 成功，Vite 仍报告既有的大 chunk 提示。
- 在 `Platform/frontend` 运行 `node.exe D:/UserTemp/step-plat-015-browser-2a6cb3c20f6047cbaa7e3f0b843349d4/browser-qa.cjs`。Edge/Playwright 模拟 API 的 7 组场景全部通过，覆盖 5 秒轮询、后台停用与请求取消、隐藏及恢复、请求去重、跨页游标和令牌切换隔离、`503`/`429`/断网保留选项、`403` 显错、轮询和恢复时的 `401` 登出，以及通过、驳回、直传和手动刷新后的双入口计数更新。未捕获 Promise 拒绝及页面异常均为 0。
- `Platform/backend` 下由 `Deploy/venv/Scripts/python.exe` 运行 `-m compileall -q app tests` 通过。通过临时 `PYTHONPATH` 加载测试依赖，设置 `STEP_PLATFORM_TEST_POSTGRES_URL` 指向独立回环 PostgreSQL 18.7 后运行 `-m pytest -q`，78 项测试、26 个子测试通过。临时数据库已停止。
- 检查 `Platform/` 下 87 个手写源码文件，最长 831 行，两处整改文件分别为 210 行和 267 行，通过 1000/1500 行门禁。`git diff --check` 通过，冻结 `Demo/` 零改动。

### 未验证边界

- 浏览器结果来自本机 Edge 与模拟 API。后端回归使用本机临时 PostgreSQL、合成记录与自制 STEP 夹具。客户真实 STEP 样本、目标环境整机压测及目标浏览器/GPU 仍按 [延期项](DEFERRED.md) 验收。
- 执行者已按三项问题提交整改。独立审核结论待第 2 轮复审，参见 [第 1 轮审核记录](REVIEW.md)。

## STEP-PLAT-015 第 1 轮 · 企业待审核数量徽标（2026-12-03）

- **范围**：管理员“模型与审核”页的企业选择列表；企业列表接口返回每个企业的待审核模型数；管理后台活动期间每 5 秒刷新企业选项数据。
- **实现**：`/admin/enterprises` 使用相关子查询返回 `pending_total`，不改变原有企业分页、权限和企业隔离边界。`EnterpriseSelect` 在支持 `appearance: base-select` 的浏览器中以右对齐琥珀色小徽标展示正数，0 或缺省值不渲染徽标；`aria-label` 保留完整“待审核 N”语义，旧浏览器退化为带空格的文本选项。
- **刷新**：`useEnterprises` 在管理后台活动且页面可见时每 5 秒重新读取企业列表；请求进行中或页面隐藏时跳过，切换到其他主视图时停止定时器，恢复后重新加载。
- **边界**：仅系统管理员可访问的企业列表接口；企业选择器的上传、邀请码和台账筛选均复用同一计数数据。全部企业选项不重复显示总数，顶部模型与审核角标继续显示范围总待审核数。

### 验证

- `Platform/frontend`: `npm.cmd test`：8 项通过。
- `Platform/frontend`: `npm.cmd run build`：构建通过；Vite 仅保留既有大 chunk 提示。
- `py -3.13 -m py_compile Platform/backend/app/api.py`：通过；`git diff --check`：通过。
- Edge/Playwright 1697×841 浏览器夹具：企业选项中待审 4/12 显示徽标，待审 0 不显示；下拉列表截图见 `D:/UserTemp/step-plat-014-qa/enterprise-pending-options.png`。5.3 秒窗口内企业接口发生定时刷新，更新后的徽标保持可见。
- 仅使用模拟 API 的浏览器证据，不将其写作真实 PostgreSQL 端到端通过。

### 未验证边界

- 当前 shell 未配置 `STEP_PLATFORM_TEST_POSTGRES_URL`；裸环境缺少 `pytest`/`httpx2`，因此未完成真实 PostgreSQL API 回归。应由独立审核者在可用后端依赖和测试数据库环境中复核企业列表相关子查询及权限返回。
