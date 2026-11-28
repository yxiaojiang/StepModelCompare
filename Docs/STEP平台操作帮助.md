# STEP 模型相似度平台操作帮助

版本：`feat/platform-v1` 本地闭环版（`STEP-PLAT-010` 已归档）
适用对象：第一次接触本项目的测试人员、业务人员和现场演示人员
更新时间：2026-11-28

## 第一次测试从哪里开始

Windows 上按第 5.5 节启动本机仿真，再按第 8.1 节导入一个自制样件、做一次三维对比。想验证注册、邀请码与企业审核，继续第 8.2 节。想从自有程序调用，使用第 7.2 节的客户端示例。

本机使用 PostgreSQL 18.7、Nginx 回环 HTTP 和前端生产构建完成了闭环验证。Chrome 与 Edge 实测使用软件 WebGL 和自制 STEP。客户真实 STEP、正式 HTTPS、目标服务器并发、办公机 GPU 和生产存储周期仍待现场验收。[独立审核归档](../CRDocs/archive/2026-11-28_STEP-PLAT-010_客户端SDK与本地仿真部署/INDEX.md)

## 一、项目功能模块

| 模块 | 给用户带来的功能 | 当前入口 | 当前状态 |
| --- | --- | --- | --- |
| React 三维对比工作台 | 登录、上传查询件、查看任务状态、候选列表、分项详情、三维并排和叠加 | 浏览器页面 | 已完成，可实际测试 |
| 账号与权限 | Bearer 登录、账号版本失效、系统管理员/企业管理员/企业用户/试用用户隔离 | 工作台和 `/api/v1/auth/*` | 已完成基础链路 |
| 企业与邀请码 | 创建企业、发放邀请码、试用账号绑定企业 | 管理后台、绑定企业页 | 可实际测试 |
| 模型入库 | 批量上传、MD5 去重、容量检查、五态流转 | 管理 API 和客户端 API | 已完成基础链路 |
| 人工审核 | 待审、通过、驳回、通过后进入索引 | 管理后台 → 模型与审核 | 可实际测试 |
| 特征提取与索引 | D1–D7 特征、版本化特征、GLB 预览 | 后台队列自动执行 | 已完成基础链路 |
| 相似度计算 | 门禁、粗排、D5 刚体对齐、精排、待复核分流 | 工作台和客户端 API | 已完成，可实际测试 |
| 队列与配额 | 异步任务、排队超时、试用次数预占和回收 | 后台自动执行 | 已完成基础链路 |
| 规则配置 | 全局/企业规则、D1–D7 权重、阈值和生效版本 | 管理后台 → 规则配置 | 可实际测试 |
| 公开试用注册 | 注册开关、验证码、五次额度 | 登录弹窗、管理后台 → 注册设置 | 可实际测试，默认关闭 |
| 客户端 API | 上传 STEP、混合对比、轮询和选中回传 | [Python / PowerShell 示例](../Platform/client_sdk/README.md) | 可实际测试 |

重要边界：相似度分数只用于检索排序和差异辅助检查，不能单独作为工程替代或放行结论。最终是否采用，必须由工程负责人结合图纸、工况和其他工程资料确认。

## 二、目录和文件作用

```text
Platform/
├─ backend/       FastAPI 后端、数据库迁移、队列和几何计算
├─ frontend/      React + Three.js 前端工作台
├─ client_sdk/    Python 和 PowerShell 接口示例
└─ deploy/        本机仿真启停、Nginx 模板和查询文件清理
Docs/
└─ STEP平台操作帮助.md  本文档
Demo/              已冻结的旧版演示目录，不属于本平台开发目录
```

不要在 `Demo/` 下安装依赖、写入测试模型或修改代码。本平台测试全部使用 `Platform/` 和单独的测试存储目录。

## 三、测试前准备

### 3.1 软件要求

- 本机仿真使用 Windows 10/11、PowerShell 7（`pwsh`）和 Nginx for Windows。将 Nginx 解压到本机目录，记下 `nginx.exe` 的完整路径。[Nginx 官方安装说明](https://nginx.org/en/docs/windows.html)
- Python 3.13。当前回归使用 Python 3.13.14。
- Node.js 22.12 或更高版本。当前回归使用 Node.js 24。
- PostgreSQL 18，服务已启动。使用新建测试库及独立模型卷。数据库端口示例为 `5432`。
- 支持 WebGL 2 的现代浏览器，例如新版 Chrome、Edge 或 Firefox。
- 至少一份可读的 `.step` 或 `.stp` 文件。建议先使用测试副本，不要直接操作客户原件。

### 3.2 首次账号准备

1. 测试库完成迁移后，按 5.3 节初始化首个系统管理员和默认全局规则。
2. 管理员登录「管理后台」，在「企业」创建企业，在「邀请码」发放该企业的邀请码。
3. 需要自助测试时，从「注册设置」开启公开注册。试用用户按 6.2 节注册后，可登录并绑定邀请码成为企业用户。

## 四、项目配置

后端通过 `STEP_PLATFORM_` 前缀读取环境变量。下面是本地测试的最小配置示例。示例密钥只用于说明格式，不能照搬到真实环境，也不要提交到 Git。

```powershell
$env:STEP_PLATFORM_DATABASE_URL = "postgresql+psycopg://step_user:请替换@127.0.0.1:5432/step_platform"
$env:STEP_PLATFORM_MODEL_VAULT = "D:\StepPlatformData\vault"
$env:STEP_PLATFORM_AUTH_PEPPER = "请生成至少32字节的独立随机字符串"
$env:STEP_PLATFORM_JWT_SECRET = "请生成至少32字节的另一条独立随机字符串"
$env:STEP_PLATFORM_RUN_QUEUE_WORKERS = "true"
$env:OPENBLAS_NUM_THREADS = "1"
```

### 4.1 常用配置项

| 配置项 | 必需 | 默认值 | 用途 |
| --- | --- | ---: | --- |
| `STEP_PLATFORM_DATABASE_URL` | 是 | `postgresql+psycopg://localhost/step_platform` | PostgreSQL 连接地址 |
| `STEP_PLATFORM_MODEL_VAULT` | 是 | 无 | STEP 原件和 GLB 预览的存储根目录（未配置时上传和预览返回 `503 STORAGE_UNAVAILABLE`） |
| `STEP_PLATFORM_AUTH_PEPPER` | 启用鉴权时必需 | 无 | 登录成功缓存的服务端密钥，至少 32 字节（两把密钥均未配时仅 `/health` 可用，鉴权接口返 `503`） |
| `STEP_PLATFORM_JWT_SECRET` | 启用鉴权时必需 | 无 | JWT 签名密钥，必须与 pepper 不同且至少 32 字节 |
| `STEP_PLATFORM_RUN_QUEUE_WORKERS` | 否 | `true` | 是否在当前后端进程启动队列和索引消费者 |
| `STEP_PLATFORM_DEFAULT_TOP_N` | 否 | `5` | 默认返回的候选数量 |
| `STEP_PLATFORM_MAX_TOP_N` | 否 | `50` | 单次对比允许的最大候选数量 |
| `STEP_PLATFORM_MAX_FILE_SIZE_BYTES` | 否 | `50000000`（50 MB） | 单个 STEP 文件上限 |
| `STEP_PLATFORM_MAX_UPLOAD_REQUEST_BYTES` | 否 | `256000000`（256 MB） | 单次 multipart 上传请求总字节上限 |
| `STEP_PLATFORM_MAX_BATCH_FILES` | 否 | `50` | 批量入库最多文件数 |
| `STEP_PLATFORM_COMPARE_JOB_TIMEOUT` | 否 | `120` 秒 | 单个对比任务计算时限 |
| `STEP_PLATFORM_QUEUE_WAIT_TIMEOUT` | 否 | `60` 秒 | 任务允许等待队列的时限 |
| `STEP_PLATFORM_REAPER_TTL` | 否 | `211` 秒 | 试用预占回收时限，必须大于前两项之和再加 30 秒 |
| `STEP_PLATFORM_SYNC_WAIT_TIMEOUT` | 否 | `25` 秒 | 同步/混合请求最多在 HTTP 内等待多久 |
| `STEP_PLATFORM_OCCT_POOL_SIZE` | 否 | `2` | OCCT 解析子进程数 |
| `STEP_PLATFORM_MAX_QUEUE_DEPTH` | 否 | `32` | 队列最大深度，满时返回 `503 QUEUE_FULL` |
| `STEP_PLATFORM_AUTH_RATE_LIMIT_MAX_ATTEMPTS` | 否 | `5` | 60 秒窗口内登录限流次数（同账号连续失败 5 次还会触发短暂锁定） |

不要把密码、token、pepper 或 JWT secret 放进 URL、截图、日志或提交记录。系统会拒绝带敏感查询参数的 URL。

## 五、第一次启动

以下命令以 PowerShell 为例，均从项目目录 `D:\TEmp\StepModelCompare` 出发。

### 5.1 安装后端依赖

```powershell
Set-Location D:\TEmp\StepModelCompare\Platform\backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

如果机器已经有项目专用虚拟环境，可以直接使用现有环境，不要把依赖安装进 `Demo/.venv`。

### 5.2 创建数据库并执行迁移

先按第 5.5 节第 1 步创建 PostgreSQL 测试库和账号，在当前终端按第四节设置好 `$env:STEP_PLATFORM_DATABASE_URL`，再在 `Platform\backend` 目录执行。

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m alembic upgrade head
```

迁移成功后，数据库应包含 `users`、`enterprises`、`models`、`model_features`、`similarity_rules`、`compare_jobs` 等表。迁移命令只应对测试数据库执行。

### 5.3 初始化管理员并启动后端

在 `Platform/backend` 目录、数据库迁移成功后运行以下命令。按提示输入密码。重复运行同名管理员时保留已有密码。

```powershell
.\.venv\Scripts\python.exe -m app.cli init-admin --username local-admin --activate-default-rule
```

自动化可用 `STEP_PLATFORM_ADMIN_PASSWORD` 为本次初始化提供密码，运行后从当前终端环境清除。

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

看到服务启动后，另开一个 PowerShell 检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

正常结果是：

```json
{"status":"ok"}
```

如果返回 `503`，先检查 PostgreSQL 是否启动、连接地址是否正确、迁移是否完成。后端终端保持运行，不要关闭。

### 5.4 启动 React 工作台

另开 PowerShell：

```powershell
Set-Location D:\TEmp\StepModelCompare\Platform\frontend
npm ci
$env:STEP_PLATFORM_API_TARGET = "http://127.0.0.1:8000"
npm run dev
```

打开 Vite 输出的地址，通常是 `http://127.0.0.1:5173`。开发代理会把 `/api` 请求转发给后端 8000 端口。

### 5.5 通过 Nginx 运行本机仿真

选择本节即可从空环境启动，依次准备测试库、依赖、运行配置及首个管理员。

#### 第一步　建 PostgreSQL 测试库

PostgreSQL 服务启动后，从「SQL Shell (psql)」或 `psql` 连接本机 `postgres` 数据库，使用安装时的数据库管理员。以下命令仅在测试角色和数据库尚未建立时运行。执行 `\password` 时输入并记住测试库角色的密码。平台管理员将在第四步另行创建。[psql 命令](https://www.postgresql.org/docs/18/app-psql.html) · [CREATE DATABASE](https://www.postgresql.org/docs/18/sql-createdatabase.html)

```sql
CREATE ROLE step_local LOGIN;
\password step_local
CREATE DATABASE step_local OWNER step_local;
\q
```

手动启动 psql 可用 `psql -h 127.0.0.1 -p 5432 -U postgres -d postgres`。未加入 PATH 时用 SQL Shell 或安装目录下的 `bin/psql.exe`。

#### 第二步　安装依赖

打开 PowerShell 7，从仓库根目录执行。已经安装过依赖时可跳到下一步。

```powershell
Set-Location D:/TEmp/StepModelCompare
py -3.13 -m venv Platform/backend/.venv
$python = (Resolve-Path Platform/backend/.venv/Scripts/python.exe).Path
& $python -m pip install -r Platform/backend/requirements.txt
npm.cmd ci --prefix Platform/frontend
```

#### 第三步　配置、启动与探活

在同一个 PowerShell 7 窗口执行。将 Nginx 路径替换成实际解压位置。密码提示输入第 1 步设置的 `step_local` 密码，命令会对连接串中的特殊字符编码。

```powershell
$python = (Resolve-Path Platform/backend/.venv/Scripts/python.exe).Path
$psqlPassword = Read-Host 'PostgreSQL step_local 的密码' -AsSecureString | ConvertFrom-SecureString -AsPlainText
$encodedPassword = [Uri]::EscapeDataString($psqlPassword)
$env:STEP_PLATFORM_DATABASE_URL = "postgresql+psycopg://step_local:$encodedPassword@127.0.0.1:5432/step_local"
Remove-Variable -Name psqlPassword,encodedPassword
$env:STEP_PLATFORM_MODEL_VAULT = Join-Path $env:LOCALAPPDATA 'StepPlatformLocal/vault'
$env:STEP_PLATFORM_AUTH_PEPPER = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:STEP_PLATFORM_JWT_SECRET = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:OPENBLAS_NUM_THREADS = '1'

./Platform/deploy/local.ps1 Start -Nginx 'D:/tools/nginx/nginx.exe'
./Platform/deploy/local.ps1 Health
```

看到 `database ok`、`frontend 200` 后，访问 `http://127.0.0.1:8080`。脚本自动构建前端、执行数据库迁移并启动队列。默认端口冲突时可在 `Start` 后加 `-Port 8189 -BackendPort 8019`，浏览器和 SDK 改用 `8189`。仿真日志默认在 `%LOCALAPPDATA%/StepPlatformSimulation`。

#### 第四步　初始化平台管理员

在仍有上述配置的 PowerShell 7 窗口运行。按提示设置平台管理员密码，随后以 `local-admin` 登录。该命令在没有生效全局规则时创建默认规则。

```powershell
$env:PYTHONPATH = (Resolve-Path Platform/backend).Path
& $python -m app.cli init-admin --username local-admin --activate-default-rule
```

完成第 8 节测试后执行 `./Platform/deploy/local.ps1 Stop`。该命令停止 Nginx 和后端，PostgreSQL 由本机数据库服务管理。以后从新终端启动时先配置同一个测试库与模型卷，重新生成 JWT 密钥会使旧令牌失效。TLS、可信代理和保留期清理详见 [部署说明](../Platform/deploy/README.md)。

### 5.6 使用一键部署面板与已部署的 `Deploy/` 目录（推荐）

如果不熟悉 PowerShell 命令行，可直接使用仓库根目录的 `deploy.bat` 图形化一键部署面板，将运行环境、前端产物、模型仓库和日志统一部署到 `D:\TEmp\StepModelCompare\Deploy`（完整部署教程与注意点见 [STEP 平台部署帮助](STEP平台部署帮助.md)）。

已部署到 `D:\TEmp\StepModelCompare\Deploy` 后的日常使用方法：

1. **直接访问工作台**：部署成功后，Nginx 与后端以独立后台进程运行，关闭 `deploy.bat` 黑框不会中断服务；直接浏览器打开 `http://127.0.0.1:8080`（或你配置的端口）即可使用。
2. **电脑重启或停止后重新启动**：确认本机 PostgreSQL 服务已启动 → 双击 `deploy.bat` → 路径、端口与密钥会自动从 `Deploy\deploy-config.json` 回填 → 填入 `step_local` 数据库密码 → 点击 **「▶️ 仅启动服务」**。
3. **停止服务与检查状态**：在部署面板点击 **「⏹️ 停止服务」** 可优雅关闭 Nginx 与后端；点击 **「🩺 健康检查」** 可随时查看服务和数据库状态。
4. **更新代码后重新部署**：拉取新代码后打开 `deploy.bat`，填入数据库密码，勾选「跳过 pip install 加速部署」（若未新增 Python 依赖），点击 **「🚀 一键部署并启动」** 即可自动停旧服务、重新构建前端、迁移数据库并重启。
5. **目录与备份提醒**：`Deploy\vault` 存放已入库的 STEP 原件和 GLB 预览文件，`Deploy\runtime` 存放 Nginx 配置和后端日志（排错首选 `backend.error.log`）；`Deploy/` 已加入 `.gitignore`，不会提交到 Git，请勿随意删除 `Deploy\vault` 或更改 `Deploy\deploy-config.json` 中的 `auth_pepper`。

## 六、普通用户操作步骤

### 6.1 登录

1. 打开 React 工作台。
2. 点击右上角“登录”。
3. 输入测试账号和密码。
4. 登录成功后，右上角会显示角色。

令牌只保留在当前页面内存中。刷新页面或点击“退出登录”后，需要重新登录。

### 6.2 注册试用账号与绑定企业

1. 登录弹窗选择「注册试用账号」。看到「公开注册当前已关闭」时，由系统管理员决定是否在「注册设置」开启。
2. 输入用户名、至少 8 位的密码和图中的 5 位验证码。看不清时点击「刷新验证码」，填写新图中的字符。
3. 注册成功后登录，试用账号有 5 次对比额度，检索范围为公开演示库。
4. 获得企业邀请码后，从「绑定企业」提交，再重新登录。企业用户可打开「模型上传与台账」。

### 6.3 提交一个 STEP 对比

1. 点击“选择 STEP 文件”。
2. 选择扩展名为 `.step` 或 `.stp` 的文件。
3. 点击“开始对比”。
4. 页面会显示“正在上传查询件”“任务已入队，等待计算”或“正在对比模型”。
5. 等待任务变成“对比完成”。网页默认使用异步模式，浏览器可以按提示继续查询任务。

第一次可使用仓库里的 `Demo/samples/rehearsal/queries/SHOW-POSE-INCH.step`。通过文件选择器读取样件，平台将入库原件、GLB 和任务文件写到独立模型卷。

### 6.4 阅读结果

对比完成后，页面会出现：

- **候选列表**：显示模型名称和相似度分数。
- **待复核**：对称歧义、数据缺失或门禁不确定的结果会单独放在这里。
- **详情**：查看 D1–D7 的原始测量、有效权重、分项分数和缺失提醒。
- **并排视图**：同时查看查询件和候选件，两个视口共享相机和缩放。
- **叠加视图**：只有通过刚体、手性和对齐门禁的候选可以叠加。叠加使用右手系旋转和平移，不做缩放或镜像。
- **记录选中**：在候选列表点击某一候选行时，页面会切换三维预览并自动触发选中回传，成功后显示“已记录选中”。同一任务内重复点击同一候选不会重复累计。

看到“部分数据未核实”“无可用分数”或“待复核”时，不要把它当成系统故障，应打开详情查看缺失原因。

### 6.5 结束操作

确认结果后点击“退出登录”。测试人员应记录：测试文件名、任务编号、任务状态、候选数量、待复核原因和浏览器版本，不要记录密码或完整 token。

## 七、管理员和接口测试

系统管理员从顶部进入「管理后台」。模型审核、企业与邀请码、规则配置、注册设置和审计日志均可在页面操作。接口调试时，可从本机开发后端打开 OpenAPI 文档查看请求体字段。

```text
http://127.0.0.1:8000/docs
```

> **注意**：当前后端直接在路由依赖中解析 `Authorization` 请求头，未在 OpenAPI 中注册全局 `Authorize` 按钮。因此请先调用 `POST /api/v1/auth/token` 登录并复制 `access_token`，再使用 `curl`、PowerShell `Invoke-RestMethod` 或 Postman/Apifox 在请求头中传入：

```text
Authorization: Bearer <access_token>
```

（表单上传和客户端对比接口也支持使用 Basic Auth 或在 multipart 表单字段中提交 `username`/`password`。）

常用接口如下：

| 目的 | 方法和路径 | 权限 |
| --- | --- | --- |
| 登录换令牌 | `POST /api/v1/auth/token`（别名 `/api/v1/auth/login`） | 无 |
| 创建企业 / 企业列表 | `POST / GET /api/v1/admin/enterprises` | `SYS_ADMIN` |
| 创建 / 查看 / 停用邀请码 | `POST / GET /api/v1/admin/invite-codes`、`DELETE /api/v1/admin/invite-codes/{invite_id}` | `SYS_ADMIN` |
| 注册状态、验证码、试用注册 | `GET /api/v1/auth/registration-status`、`GET /api/v1/auth/registration-captcha`、`POST /api/v1/auth/register` | 匿名，验证码与注册需开启 |
| 更新注册开关 | `PATCH /api/v1/admin/settings/registration` | `SYS_ADMIN` |
| 绑定邀请码 | `POST /api/v1/auth/bind-invite` | 已登录试用用户 |
| 查看模型列表 / 详情 / 预览 | `GET /api/v1/models`、`GET /api/v1/models/{model_id}`、`GET /api/v1/models/{model_id}/glb` | 已登录（按企业/公开隔离） |
| 查看待审模型 | `GET /api/v1/admin/models/pending` | `SYS_ADMIN` |
| 批量上传待审模型 | `POST /api/v1/client/models/batch-upload` | 企业账号（或 `SYS_ADMIN` 指定 `enterprise_id`） |
| 管理员直传（直接进 `INDEXING`） | `POST /api/v1/models/batch-upload` | `SYS_ADMIN`（须指定 `enterprise_id`） |
| 通过 / 驳回待审模型 | `POST /api/v1/admin/models/{model_id}/approve`、`/reject` | `SYS_ADMIN` |
| 查看生效规则 | `GET /api/v1/rules/active` | 已登录 |
| 规则列表 / 创建 / 激活 | `GET / POST /api/v1/admin/rules`、`POST /api/v1/admin/rules/{rule_id}/activate` | `SYS_ADMIN` |
| 网页对比 / 轮询 / 选中 | `POST /api/v1/compare/upload`、`GET /api/v1/compare/jobs/{job_id}`、`POST .../select` | 已登录 / 任务所属账号 |
| 网页任务查询件 / 候选件 GLB | `GET /api/v1/compare/jobs/{job_id}/query/glb`、`GET .../models/{model_id}/glb` | 已完成 Web 任务所属账号 |
| 客户端对比 / 轮询 / 选中 | `POST /api/v1/client/compare`、`GET /api/v1/client/compare/{job_id}`、`POST .../select` | 已登录 / 任务所属账号 |

规则请求体字段较多，第一次使用建议在 Swagger 中展开 `ComparisonRule` 查看当前版本的完整字段，不要根据旧文档手写不完整 JSON。

### 7.1 管理员审核流程

1. 企业账号进入「模型上传与台账」，选择一个或多个 STEP 后点击「上传并提交审核」。
2. 管理员进入「模型与审核」，按「待审核」筛选后勾选需要处理的模型。通过后进入索引，驳回时填写原因。经授权的样件可勾选「设为公开演示模型」。
3. 点击「刷新台账」，待状态变为「已入库」后再检索。解析失败可在台账查看原因。管理员还可选企业直传，直传模型直接进入索引并产生审计记录。

### 7.2 客户端示例

用已绑定企业的账号运行以下 PowerShell 7 命令。首次调用上传与第 8 节不同的样件，输出 `accepted[].status=PENDING`。管理员通过并确认「已入库」后，执行异步对比，示例会从 `202` 轮询到 `DONE`。使用非默认端口时添加 `-Origin`。

```powershell
./Platform/client_sdk/example.ps1 -Action Upload -Username step-tester -File 'Demo/samples/development/DEV-BASE.step'
# 在管理后台审核，待台账显示已入库。
./Platform/client_sdk/example.ps1 -Action Compare -Username step-tester -File 'Demo/samples/rehearsal/queries/SHOW-POSE-INCH.step' -Mode async -SelectBest
```

省略 `-Mode async` 可观察混合模式，在等待窗口内完成返回 `200`，超过窗口返回 `202`。有通过门禁的候选时，`-SelectBest` 回传榜首。其余选项见 [Python 和 PowerShell 示例](../Platform/client_sdk/README.md)。

## 八、推荐的实际测试顺序

### 8.1 首次三维对比（管理员直传）

1. 以 `local-admin` 登录，进入「管理后台 → 企业」，创建测试企业，例如名称「本地测试」、编码 `step-local`，容量使用表单默认值。
2. 进入「管理后台 → 模型与审核」，在「管理员直传」选中该企业，上传 `Demo/samples/rehearsal/queries/SHOW-POSE-INCH.step`。点击「上传并进入索引」。
3. 点击「刷新台账」，确认样件从「索引中」转为「已入库」。
4. 返回「三维对比工作台」，用同一份 STEP 作为查询件。点击「开始对比」，等待「对比完成」，查看候选、D1–D7 详情和并排预览。通过对齐门禁的候选可以点击「叠加」。
5. 点击候选，确认页面提示「已记录选中」。同一任务重复点同一候选，台账的选中次数只增加一次。管理后台的审计日志可查看直传事件。

### 8.2 注册、企业审核与权限

1. 系统管理员在「注册设置」点击「开启公开注册」，在「邀请码」为测试企业建一个未过期的邀请码。
2. 在另一个浏览器或无痕窗口注册 `step-tester`。登录后从「绑定企业」提交邀请码，再重新登录。此时应出现「模型上传与台账」。
3. 企业用户上传一份不同的 STEP，例如 `Demo/samples/development/DEV-HOLE.step`，确认台账显示「待审核」。管理员从「模型与审核」勾选并提交通过，刷新台账直到显示「已入库」。准备测试试用配额时，可在通过前将该自制件设为公开演示模型。
4. 再注册一个试用账号来测试额度。试用账号只查询公开演示库，成功对比 5 次后第 6 次应提示超限。企业 A 的账号无法读取企业 B 的私有模型或任务。同企重复上传应幂等去重。可用 `Demo/samples/rehearsal/queries/SHOW-DAMAGED.stp` 观察失败提示。
5. 可用同一套环境执行第 7.2 节客户端测试。完成后在后台关闭公开注册。

### 8.3 浏览器和性能测试

- 通过 5.5 节仿真地址在 Chrome 和 Edge 各执行一次「企业上传 → 管理员审核 → 工作台提交 → 两个 GLB 预览 → 选中回传」流程，记录浏览器版本和耗时。
- 检查 WebGL 2 是否开启，确认两个视口都能旋转和缩放。
- 使用 3–5 个不同复杂度的 STEP，记录上传大小、排队时间、计算时间和失败原因。
- 不要在第一次测试就并发上传大量客户原件。队列、存储和 OCCT 资源上限仍需结合真实样本校准。

## 九、常见问题

| 现象 | 常见原因 | 处理方式 |
| --- | --- | --- |
| 页面打不开 | 代理未启动或端口冲突 | 执行 `./Platform/deploy/local.ps1 Health`，检查启动地址和运行目录日志 |
| 页面能开但登录失败 | 后端未启动、密钥未配、账号不存在 | 检查后端终端、`/health` 和测试账号 |
| `/health` 返回 503 | PostgreSQL 不可达 | 检查数据库服务、端口、角色密码和 `STEP_PLATFORM_DATABASE_URL` |
| 上传返回 `STORAGE_UNAVAILABLE` | 未配置模型存储或不是 PostgreSQL | 设置 `STEP_PLATFORM_MODEL_VAULT`，使用 PostgreSQL |
| 上传返回 `FORBIDDEN` | 当前角色没有企业上传权限 | 使用企业账号或让管理员绑定企业 |
| 上传或对比返回 `RULE_NOT_CONFIGURED` | 没有激活可用规则（HTTP 503） | 由系统管理员创建并激活全局或对应企业规则 |
| 任务长时间排队 | 队列没有消费者或队列已满 | 确认 `STEP_PLATFORM_RUN_QUEUE_WORKERS=true`，查看后端日志 |
| 对比失败返 422（`INVALID_STEP_FILE`）或模型入库变 `PARSE_FAILED` | STEP 损坏、格式不支持或模型超出解析限制 | 更换可读文件，记录错误码和文件规模（注意：对比任务状态为 `FAILED`，模型台账状态才是 `PARSE_FAILED`） |
| 候选显示“待复核” | 对称、手性、缺项或门禁未通过 | 查看详情，不要强行当作可靠排名 |
| 叠加按钮不可用 | 对齐门禁未通过、规则禁用 D5 或候选预览缺失 | 使用并排视图与详情核对原因，按第 8.1 节验证已入库样件 |
| 旧任务没有查询件预览 | 历史任务缺少查询 GLB，或已超过保留期并清理 | 重新提交查询件 |

## 十、现场待验范围

1. 客户 20–50 件 STEP 到位后，确认协议、PMI、材料和实体分布，盘点解析及对齐耗时，冻结规则、正例集、超时及找回率门槛。
2. 在选定目标部署环境验证 HTTPS、可信代理真实 IP、多进程限流与验证码路由、并发队列、OCCT 内存限制和目标浏览器/GPU。
3. 业务与运维签认备份、容量告警和原件保留期。过期查询原件和预览可用部署包的干跑和清理命令处理。[延期清单](../CRDocs/DEFERRED.md)

## 十一、开发者回归命令

以下命令用于开发人员复核，不是普通业务人员的日常操作：

```powershell
# 后端（设置专用测试 PostgreSQL 地址，否则数据库集成用例会跳过）
Set-Location D:\TEmp\StepModelCompare
$env:PYTHONPATH = (Resolve-Path Platform\backend).Path
$env:OPENBLAS_NUM_THREADS = "1"
$env:STEP_PLATFORM_TEST_POSTGRES_URL = "postgresql+psycopg://postgres@127.0.0.1:5432/postgres"
$env:STEP_PLATFORM_DATABASE_URL = $env:STEP_PLATFORM_TEST_POSTGRES_URL
python -m compileall -q Platform/backend
python -m unittest discover -s Platform/backend/tests

# 前端
Set-Location Platform/frontend
npm test
npm run build
```

本地闭环实测及独立审核见 [STEP-PLAT-010 归档](../CRDocs/archive/2026-11-28_STEP-PLAT-010_客户端SDK与本地仿真部署/INDEX.md) 与 [详细开发计划](STEP模型相似度对比与检索系统详细开发计划.md)。
