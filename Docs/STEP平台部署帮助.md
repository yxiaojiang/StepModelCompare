# STEP 平台部署帮助

版本：`feat/platform-v1` 一键部署版  
适用对象：在 Windows 本机或内网演示机上部署、启停和维护 STEP 模型相似度对比平台的实施与测试人员  
更新时间：2026-11-28

---

## 一、部署前软件准备

本平台采用「**Nginx（网页门卫） + FastAPI（Python 后端与队列） + PostgreSQL（数据库）**」架构。部署前需准备以下 4 个基础软件：

| 软件 | 版本要求 | 安装与准备要点 |
| --- | --- | --- |
| **Python** | 3.13（64 位） | 官网安装即可，建议勾选「Add to PATH」及安装 `py` 启动器。 |
| **Node.js（含 npm）** | 22.12 或更高 | 官网下载 LTS 版本安装，用于构建前端静态网页。 |
| **PostgreSQL** | 18 | 从 [PostgreSQL Windows 下载页](https://www.postgresql.org/download/windows/) 下载安装；端口保持默认 `5432`；**务必记住安装时为 `postgres` 超级管理员设置的密码**；安装完成后保持 PostgreSQL Windows 服务处于运行状态。 |
| **Nginx for Windows** | Stable 稳定版 | 从 [Nginx 官方下载页](https://nginx.org/en/download.html) 下载 Windows `.zip` 压缩包，解压到**纯英文、无空格**目录（例如 `D:\tools\nginx`），确认目录内存在 `nginx.exe`。 |

> **说明**：如果使用本文的一键图形化部署面板（`deploy.bat`），**不需要**额外安装 PowerShell 7，也不需要手动打开 `psql` 命令行建库。仅在需要手动运行 `Platform/deploy/local.ps1` 或 `Platform/client_sdk/example.ps1` 时才需安装 PowerShell 7。

---

## 二、一键图形化部署步骤

### 第一步：打开一键部署面板

双击项目根目录下的 `deploy.bat`（路径：`D:\TEmp\StepModelCompare\deploy.bat`）。  
系统会弹出一个命令行窗口（请保持它打开，不要关闭），并自动在默认浏览器中打开**「STEP 模型对比平台 · 一键部署面板」**。

> **注意**：`deploy.bat` 必须保持 Windows 的 `CRLF` 换行符格式；如果编辑过该文件导致双击一闪而过，请确认换行符为 `CRLF`。

### 第二步：核对环境检测结果

页面顶部「1. 本机软件环境检测」会显示 4 张卡片：
- **绿色（✅）**：已检测到且可用。
- **红色（❌）**：未检测到或服务未启动。安装完软件后可点击右上角 **「🔄 重新检测本机环境」** 刷新。

### 第三步：填写路径与部署参数

1. **软件路径与部署目录**：
   - `Python 3.13 路径`、`npm 路径`：面板会自动探测并预填，一般无需修改。
   - `Nginx (nginx.exe) 路径`：填入解压后的完整路径（如 `D:\tools\nginx\nginx.exe`）。路径中不要包含双引号、`$` 符号或换行。
   - `部署目标根目录`：默认为 `D:\TEmp\StepModelCompare\Deploy`；其下的模型存储目录（`vault`）与运行日志目录（`runtime`）会自动跟随联动。
2. **PostgreSQL 数据库配置**：
   - `数据库地址` / `端口`：默认 `127.0.0.1` / `5432`。
   - `应用数据库名` / `应用数据库用户名`：默认均为 `step_local`。
   - `应用数据库密码`：自定义一个密码，平台后端将使用它连接 `step_local` 数据库。
   - 勾选 **「首次部署：自动创建 step_local 角色和数据库」**，并填写 PostgreSQL 超级管理员账号（默认 `postgres`）与安装时设置的管理员密码。面板会通过 `psycopg` 自动创建角色和数据库，免去手动执行 SQL。
3. **端口、密钥与平台初始管理员**：
   - `网页访问端口 (Nginx)`：默认 `8080`；`后端服务端口 (FastAPI)`：默认 `8000`（两个端口不可相同，如被占用可改用如 `8189` / `8019`）。
   - `AUTH_PEPPER` 与 `JWT_SECRET`：首次打开会自动生成 64 位随机十六进制密钥，部署后会自动保存在 `Deploy\deploy-config.json` 中。
   - `平台初始管理员账号`：默认 `local-admin`；填写至少 8 位的登录密码，并保持勾选「同时激活默认三维比对规则」。

### 第四步：一键部署并验证

点击 **「🚀 一键部署并启动」**，面板会按顺序自动完成以下 6 个阶段并在底部实时输出日志：
1. 在 `Deploy\venv` 创建独立 Python 3.13 虚拟环境并安装 `Platform\backend\requirements.txt`（首次安装需下载 OCCT 等依赖，请耐心等待几分钟）。
2. 连接 PostgreSQL 自动创建 `step_local` 角色与数据库（如勾选）。
3. 构建前端静态页面（`npm run build`）并将产物复制到 `Deploy\frontend`。
4. 执行数据库表结构迁移（`alembic upgrade head`）。
5. 初始化平台管理员账号与默认比对规则（`python -m app.cli init-admin`）。
6. 生成 `Deploy\runtime\nginx.conf`、执行 `nginx -t` 校验、启动后端与 Nginx，并自动探活 `/health` 与首页。

看到日志提示 `database=ok, frontend=200` 且出现绿色的 **「🌐 打开工作台 (http://127.0.0.1:8080)」** 按钮时，即表示部署成功！点击按钮并用 `local-admin` 登录即可开始使用。

---

## 三、`Deploy` 部署目录结构说明

一键部署完成后，所有运行产物集中存放在 `D:\TEmp\StepModelCompare\Deploy` 下，与源代码目录隔离：

```text
D:\TEmp\StepModelCompare\Deploy\
├─ venv\                独立的 Python 3.13 虚拟环境（后端全部依赖）
├─ frontend\            构建好的前端静态网页（Nginx 直接对外提供）
├─ vault\               STEP 模型原件、生成的 GLB 三维预览与查询临时文件
├─ runtime\             运行期目录
│  ├─ nginx.conf        自动生成的 Nginx 配置文件
│  ├─ state.json        当前运行中的 Nginx 与后端进程 PID 及访问地址
│  ├─ logs\             Nginx 错误日志（error.log）与 PID 文件
│  ├─ temp\             Nginx 临时上传缓冲目录
│  ├─ backend.out.log   后端标准输出日志
│  └─ backend.error.log 后端错误日志（排查启动/运行故障首选）
└─ deploy-config.json   已保存的部署路径、端口及持久化密钥（不含数据库/管理员明文密码）
```

> **安全说明**：`/Deploy/` 已加入仓库根目录 `.gitignore`，其中的虚拟环境、上传模型、运行日志与本地密钥**不会被提交到 Git**。

---

## 四、已部署环境的日常使用与维护

部署成功后，以后日常使用 `D:\TEmp\StepModelCompare\Deploy` 的方式如下：

### 1. 日常使用（服务已在运行）
- **关闭部署面板的黑框不影响已启动的平台服务**（Nginx 和 FastAPI 后端以独立后台进程运行）。
- 只要电脑没重启、服务没停止，平时直接用浏览器打开 `http://127.0.0.1:8080` 即可使用，不需要每次都开 `deploy.bat`。

### 2. 电脑重启后，或手动停止后重新启动
1. 确认 PostgreSQL Windows 服务已启动（默认开机自启）。
2. 双击 `deploy.bat` 打开部署面板（路径、端口和密钥都会从 `Deploy\deploy-config.json` 自动回填）。
3. 填入 **应用数据库密码**（出于安全考虑，面板不把数据库密码明文落盘）。
4. 直接点击 **「▶️ 仅启动服务」**（秒级启动，无需重新安装依赖和构建前端）。
5. 看到健康检查通过后，点击 **「🌐 打开工作台」**。

### 3. 停止服务与健康检查
- **停止服务**：双击 `deploy.bat` → 点击 **「⏹️ 停止服务」**，面板会先关闭 Nginx 入口，再通知后端等待在途比对任务优雅结束后退出。
- **健康检查**：点击 **「🩺 健康检查」**，可即时核对 Nginx 进程、后端进程、数据库连接（`/health`）和前端页面状态。

### 4. 拉取最新代码后更新部署
当 `Platform/` 下的前端或后端代码有更新时：
1. 双击 `deploy.bat` 打开部署面板。
2. 填入应用数据库密码（如已初始化过数据库和管理员，可取消勾选「自动创建数据库」、管理员密码留空）。
3. 如果 `requirements.txt` 没有新增依赖，勾选 **「如果 Deploy/venv 已装好依赖，跳过 pip install 加速部署」**。
4. 点击 **「🚀 一键部署并启动」**，面板会自动停旧服务、重新构建前端、执行增量数据库迁移并重启服务。

---

## 五、关键注意点与常见排错

1. **不要随意修改 `AUTH_PEPPER`**：
   - `AUTH_PEPPER` 参与用户密码哈希与鉴权缓存，部署后已被保存在 `Deploy\deploy-config.json` 中。若后续重新生成并替换它，会导致已创建的账号无法用原密码登录。
   - 修改 `JWT_SECRET` 不会影响密码，但会使之前已登录的令牌立即失效（重新登录即可）。
2. **保护好 `Deploy\vault` 与 PostgreSQL 数据库**：
   - 平台业务数据由「PostgreSQL 中的表记录」和「`Deploy\vault` 中的 STEP/GLB 文件」两部分共同组成。备份或迁移时须两者同步备份，切勿单独删空 `vault` 目录。
   - 长期运行后，可按 [Platform/deploy/README.md](../Platform/deploy/README.md) 使用 `cleanup_queries.py` 定期清理过期的查询临时文件。
3. **常见故障排查**：
   - **页面打不开**：先点「🩺 健康检查」；若提示进程已退出，查看 `Deploy\runtime\backend.error.log` 和 `Deploy\runtime\logs\error.log`。
   - **启动提示端口被占用**：修改面板中的网页端口（如 `8189`）或后端端口（如 `8019`）后重新启动。
   - **数据库连接失败**：检查 Windows 服务中 `postgresql-x64-18` 是否正在运行，以及面板中填写的 `step_local` 密码是否正确。
   - **不要动 `Demo/` 目录**：`Demo/` 是冻结的旧版演示目录，与正式平台和 `Deploy/` 完全无关。

---

## 六、相关文档

- 平台功能与测试流程：[STEP 平台操作帮助](STEP平台操作帮助.md)
- 命令行仿真部署与高级配置（TLS / 查询清理）：[Platform/deploy/README.md](../Platform/deploy/README.md)
- 客户端 API 调用示例：[Platform/client_sdk/README.md](../Platform/client_sdk/README.md)
