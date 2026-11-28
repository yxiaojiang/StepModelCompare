# STEP 平台本地仿真部署

本机仿真链路为 Nginx 同源静态站和 `/api/` → 单进程 FastAPI 与常驻队列 → PostgreSQL 与独立模型卷。启动、探活和停止脚本面向 Windows PowerShell 7。客户目标系统及正式运维契约由阶段 1 冻结。

## 准备

1. 安装 [项目所需 Python 和 Node.js](../../Docs/STEP平台操作帮助.md)，用 `Platform/backend/.venv` 安装后端依赖，在仓库根目录执行 `npm.cmd ci --prefix Platform/frontend`。
2. 解压 Nginx for Windows，用 `-Nginx` 指定 `nginx.exe` 的全路径，或将其目录加入 PATH。[Nginx 官方安装说明](https://nginx.org/en/docs/windows.html)
3. 准备可连接的测试 PostgreSQL 数据库和独立存储目录。按 [配置一节](../../Docs/STEP平台操作帮助.md#四项目配置) 设置 `STEP_PLATFORM_DATABASE_URL`、`STEP_PLATFORM_MODEL_VAULT`、`STEP_PLATFORM_AUTH_PEPPER`、`STEP_PLATFORM_JWT_SECRET`。脚本在启动时迁移该库并启用常驻队列，数据库进程由使用者管理。

## 启停与健康检查

```powershell
./Platform/deploy/local.ps1 Start -Nginx 'D:/tools/nginx/nginx.exe'
./Platform/deploy/local.ps1 Health
# 在另一个操作终端使用完毕后停止仿真。
./Platform/deploy/local.ps1 Stop
```

默认访问 `http://127.0.0.1:8080`，后端回环端口为 `8000`。端口冲突时可用 `-Port`、`-BackendPort` 覆盖。现有 Python 虚拟环境通过 `-Python` 指定。状态、日志和临时请求缓冲位于 `%LOCALAPPDATA%/StepPlatformSimulation`。如果传入 `-Runtime`，后续探活和停止应使用同一目录。

`Start` 构建前端、检查 Nginx 配置、执行 `alembic upgrade head`，再启动后端和代理。`Health` 核对受管进程、`/health` 的数据库响应及静态入口。`Stop` 先关闭代理入口，再通知后端结束服务及队列线程，在途任务可在配置的工作期限内结束。

首次启动后用已配置的后端虚拟环境运行以下命令。按提示输入管理员密码。

```powershell
$env:PYTHONPATH = (Resolve-Path Platform/backend).Path
./Platform/backend/.venv/Scripts/python.exe -m app.cli init-admin --username local-admin --activate-default-rule
```

## 代理和 TLS

- `/api/` 同源转发，Vite `dist/` 由 Nginx 提供。上传请求体使用后端配置的字节上限（默认 256,000,000）。没有 `Authorization` 的 multipart 路径额外限制为默认 8,000,000 字节、每 IP 5 次/分钟（允许短时突发）及最多 2 个并行请求。请求头和请求体两次读操作之间的超时均为 10 秒。较大上传使用 Bearer 头。[Nginx 代理文档](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)
- Nginx 覆盖传给后端的客户端 IP 和协议头。Uvicorn 只信任回环上的代理。移植模板时，后端端口应只向受信代理开放。存在外层代理时，先冻结其地址与真实 IP 链路，再验证限流和头部覆盖。模板关闭访问日志，后端进程也禁用访问日志。
- 本机可同时传入 `-Certificate` 和 `-CertificateKey` 启用 TLS，使用系统已信任且 SAN 包含 `127.0.0.1` 的 PEM 证书及对应私钥。下发到目标机器时使用实际域名、正式证书和独立保护的只读私钥路径。仿真配置监听回环地址。

## 查询文件保留

使用与后端相同的数据库、存储卷及运行账号。先干跑，核对范围后再执行删除。

```powershell
$env:PYTHONPATH = (Resolve-Path Platform/backend).Path
$python = './Platform/backend/.venv/Scripts/python.exe'
& $python Platform/deploy/cleanup_queries.py --retention-days 30
& $python Platform/deploy/cleanup_queries.py --retention-days 30 --apply
```

干跑为默认行为，也可传入 `--dry-run`。脚本仅扫描存储卷 `queries/` 内符合服务端命名的 `.step`、`.stp` 和 `.glb`。终结任务按数据库完成时间和文件修改时间判断，孤立文件按文件修改时间判断。保留在途任务及模型引用，跳过链接和文件身份有变的条目。与上传登记冲突的批次跳过，以便下次再处理。任务和比对结果记录保留，过期网页查询件的 GLB 将无法查看。

目标机的保留期由业务与运维确认，确认后可用外部计划任务定期调用。正式运行前先用代表性存储样本统计扫描耗时和释放空间。
