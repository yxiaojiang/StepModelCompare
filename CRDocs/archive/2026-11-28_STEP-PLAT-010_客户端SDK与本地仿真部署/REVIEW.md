# 独立代码审核记录

> 本文件只保留当前任务最近 3 轮独立审核与整改交接。[归档与交接规则](../../README.md) · [上一任务 STEP-PLAT-009 归档](../../archive/2026-11-28_STEP-PLAT-009_公开注册防刷与管理员初始化/REVIEW.md)

## 第 1 轮独立审核 — STEP-PLAT-010（2026-11-28）

- **审核结论**：`APPROVED`（0 个 P0，0 个 P1，1 个 P2 非阻断建议）
- **审核基线与范围**：分支 `feat/platform-v1`，差异基线 `2810138`，覆盖工作区 `STEP-PLAT-010` 全部改动与新增文件（`Platform/client_sdk/{README.md,example.py,example.ps1}`、`Platform/deploy/{README.md,cleanup_queries.py,local.ps1,local_backend.py,nginx.conf.template}`、`Platform/backend/app/db/query_storage.py`、`Platform/backend/app/{workflow_api.py,repository/quota.py}`、`Platform/backend/tests/test_workflow_api.py`、`Docs/STEP平台操作帮助.md` 及 `CRDocs/DEFERRED.md` 更新）。已排除不属于本轮的 `.claude/Rules.md` 与 `Tools/`。审核者未修改业务代码，未提交 Git，未改动 `Demo/`。

### 重点复核结论

1. **客户端 SDK（Python & PowerShell）（通过，附 1 项 P2 建议）**
   - **完整链路与流式传输**：`example.py:53-98,123-138` 与 `example.ps1:82-133` 均经 `POST /api/v1/auth/token` 换取 Bearer 令牌，分别使用 `httpx` 文件流和 `.NET StreamContent` 发送 `files[]` 批量待审上传与 `file` 对比查询件；正确处理混合模式即时 `200`、异步 `202` 按 `Retry-After`（限幅 `1..30` 秒）轮询及显式 `--select-model-id` / `--select-best` 选中回传。
   - **同任务同源绑定与凭证防泄漏**：两脚本均禁止非回环 HTTP（远程强制 HTTPS）、禁用自动重定向（`follow_redirects=False` / `AllowAutoRedirect = $false`）与环境代理（`trust_env=False` / `UseProxy = $false`）、拒绝 URL 含查询串/片段/用户信息；轮询严格校验 `Location == f"/api/v1/client/compare/{job_id}"` 且返回体 `job_id` 与当前任务一致，防止令牌被诱导发往他处；密码仅取自环境变量或隐藏输入，错误输出仅保留 HTTP 状态码与白名单正则校验的 `error_code`。
   - **超时与失败追踪**：超时分支均明确保留并输出 `job_id`；非 `200/202` 轮询失败时未打印 `job_id`，已登记为非阻断建议 `PLAT-010-P2-1`。
2. **Nginx 仿真部署与可信代理配置（通过）**
   - **同源静态站与两档体积上限**：`nginx.conf.template:36-86` 托管 `Platform/frontend/dist` 并转发 `/api/` 与 `/health`；全局默认 `client_max_body_size 64k`；上传端点带 `Authorization` 时使用 `@BODY_LIMIT@`（默认 `256000000`）且关闭 `proxy_request_buffering` 使 FastAPI 先鉴权；无 `Authorization` 时经 `map` + `rewrite ^ /_form_upload$uri last` 进入 `internal` 路由（外部不可直访），强制施加 `@FORM_LIMIT@`（默认 `8000000` 且不高于 `@BODY_LIMIT@`）、每 IP `rate=5r/m burst=2 nodelay`（返 `429`）、并发上限 `2`（返 `429`）以及 `client_header_timeout 10s` / `client_body_timeout 10s`。
   - **代理头覆盖与 Uvicorn 信任边界**：`nginx.conf.template:44-48` 强制覆盖 `X-Real-IP`、`X-Forwarded-For` 为 `$remote_addr`、覆盖 `X-Forwarded-Proto` 并清空 `Forwarded` 头，关闭访问日志；`local_backend.py:11-15` 仅绑定 `127.0.0.1`、`workers=1`、`proxy_headers=True`、`forwarded_allow_ips="127.0.0.1"`、`access_log=False`。`local.ps1` 具备 `lifecycle.lock` 文件锁、PID+启动时间戳双重校验、先停 Nginx 再优雅停后端队列。
3. **查询文件保留期清理与并发互斥（通过）**
   - **入队事务锁闭环**：`workflow_api.py:313-326` 的 `_enqueue_upload` 在 `READ COMMITTED` 事务内先调用 `lock_query_storage(connection, writer=True)` 取得 PostgreSQL 事务级共享咨询锁 `781_340_024`，再执行 `save_step` 封存原件并复用同一连接调用 `enqueue_compare`（`quota.py:61-67`）提交 `CompareJob`，确保原件落盘到数据库登记之间清理器无法抢占删除。
   - **清理端防误删守卫**：`cleanup_queries.py:32-95` 默认干跑（仅 `--apply` 删除），仅扫描 `queries/(enterprise|user)-<id>/<32hex>.(stp|step|glb)`，拒绝符号链接、Windows 重解析点（`FILE_ATTRIBUTE_REPARSE_POINT`）与硬链接（`st_nlink != 1`）；按批次（100 件）在 `READ COMMITTED` 事务内尝试非阻塞独占锁（`pg_try_advisory_xact_lock`），占锁失败即整批跳过；取得独占锁后重查 `CompareJob`（保护全部非 `DONE/FAILED`、`finished_at IS NULL` 及 `finished_at > cutoff` 任务的 `.step`/`.stp`/`.glb`）、`Model.storage_path` 与 `ModelFeature.glb_path`，删除前再次 `lstat` 核对目录与文件身份（含 `st_mtime_ns` / `st_ctime_ns`），且不修改数据库历史记录。与上传并发和 Worker 处理 `RUNNING` 任务期间均不会误删。
4. **浏览器冒烟与证据边界核对（通过）**
   - 执行者记录了 Chrome `158.0.8127.37`（全流程 35.807s）与 Edge `158.0.4370.45`（全流程 27.428s）在回环 Nginx + 软件 WebGL（SwiftShader）下完成注册开关/SVG 刷新、企业上传、管理员批量通过、台账已入库、工作台轮询、双 GLB 预览、D5 详情、三维叠加与选中回传。证据口径如实标注为本机回环 HTTP、软件 WebGL 与 Demo 自制样件，未夸大为生产或客户硬件验收。

### 分级问题清单

- **P0（阻断）**：无
- **P1（阻断）**：无
- **P2（非阻断建议）**：
  1. **`PLAT-010-P2-1`（OPEN｜客户端 SDK 轮询遇到非 `200/202` 错误或中断时未输出 `job_id`）**
     - **位置**：`Platform/client_sdk/example.py:70,85-86`、`Platform/client_sdk/example.ps1:110,123`
     - **复核证据**：两份脚本在轮询**超时**分支均准确输出了 `任务 {job_id} 轮询超时...`，但在提交返回后仅打印 `提交对比返回 HTTP 202。`；若后续轮询返回 `422`/`504`/`500` 或网络中断，错误文案不包含 `job_id`。
     - **影响与建议**：不影响安全与功能闭环，但排障时调用方需额外查阅日志才能定位任务号。建议在提交返回日志或轮询失败异常中附带 `job_id`（已登记至 [`DEFERRED.md`](DEFERRED.md)）。

### 独立验证结果与证据边界

审核者于 2026-11-28 在 Windows 环境（Python 3.13 虚拟环境 `step-plat-001-venv`、Node.js v24.18.0 / npm 11.16.0、Nginx 1.31.10、本机独立临时 PostgreSQL 18.7 端口 `56442`，测毕即停库清理）完成以下验证：

- **亲自复现并独立通过**：
  - **PostgreSQL 18.7 后端测试**：`SHOW server_version` 返回 `18.7`；`python -m pip check` 与 `python -m compileall -q Platform` 通过；清理专项 `unittest ... -k query_retention -v` **1/1 通过**（`4.598s`）；全量 `unittest discover -s Platform/backend/tests -v` **77/77 通过**（`190.643s`，0 跳过、0 失败），Alembic 元数据检查通过（`No new upgrade operations detected.`）。
  - **前端测试与生产构建**：`npm.cmd test --prefix Platform/frontend` **7/7 通过**（`152.46ms`）；`npm.cmd run build --prefix Platform/frontend` Vite 8.4.0 构建成功（`230ms`）。
  - **Nginx 配置校验**：使用本机 `nginx-1.31.10\nginx.exe` 对渲染后的 `nginx.conf.template` 执行 `nginx -t`，返回 `syntax is ok` / `test is successful`（退出码 `0`）。
  - **PowerShell 语法与工程门禁**：对 `Platform/client_sdk/example.ps1` 与 `Platform/deploy/local.ps1` 按 UTF-8 读取执行 PowerShell AST 语法解析，均 **0 错误**（两脚本面向 UTF-8 默认编码的 PowerShell 7，已在文件头与文档声明）；手写源码共 83 个文件，最长 775 行（`tests/test_workflow_api.py`），生产源码最长 389 行（`app/workflow_api.py`），远低于 1000/1500 行门禁；`git diff --check` 退出码 `0`；`git diff --exit-code demo-v0.3.1 -- Demo/` 退出码 `0`。
- **仅核对源码与执行者记录（未在本会话重跑）**：
  - Python / PowerShell 7 客户端经实时回环 Nginx 的端到端上传/对比/选中调用（本机未装 PowerShell 7 `pwsh.exe`）、Nginx 实时两档 `413`/`429` 压测，以及 Playwright 驱动 Chrome/Edge 软件 WebGL 交互冒烟。
- **尚未验证（目标环境延期项）**：
  - 客户 20–50 件真实 STEP 样本（`PLAT-DEF-001`）、目标服务器多进程并发与跨进程限流（`PLAT-DEF-002` / `PLAT-005-P2-2`）、正式 HTTPS 证书挂载与外层可信代理协同（`PLAT-DEF-003` / `PLAT-006-P2-1`）、客户办公机硬件 GPU WebGL 表现及生产存储卷保留期与容量告警，继续由 [`DEFERRED.md`](DEFERRED.md) 跟踪。
