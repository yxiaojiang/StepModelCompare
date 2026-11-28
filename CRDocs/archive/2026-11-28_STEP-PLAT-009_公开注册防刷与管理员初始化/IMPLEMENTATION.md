# 执行者实施与自测交接记录

## STEP-PLAT-009 第 1 轮 · 2026-11-28

实施分支 `feat/platform-v1`，基线 `7e0580e`。[STEP-PLAT-008 独立审核归档](../../archive/2026-11-28_STEP-PLAT-008_可视化管理后台/INDEX.md)。

### 实施内容

- [注册设置迁移](../../../Platform/backend/alembic/versions/0004_registration_settings.py) 创建并初始化默认关闭的注册开关。回滚删除开关表，保留账号和审计。公开状态可匿名读取，只有系统管理员可切换，实际状态变更与审计同事务。公开注册在写入账号事务内持共享锁重查开关，覆盖验码后慢哈希期间被关闭的情形。[注册设置](../../../Platform/backend/app/auth/registration.py)
- [注册 API](../../../Platform/backend/app/registration_api.py) 在签发验证码和提交注册时分别复用进程内 IP 限流。服务端用标准库生成带随机干扰和偏移的 SVG 路径，HMAC 签名令牌配合有界 LRU/TTL，合法签名的验证码在核销时先原子移除，再判定答案。账号以 Argon2id 存储密码，初始角色为试用、计数为零，注册审计同事务，成功响应返回五次对比额度。错误响应使用固定内容，URL 凭证守卫覆盖验证码令牌和答案。[验证码实现](../../../Platform/backend/app/auth/captcha.py) · [账号服务](../../../Platform/backend/app/auth/service.py)
- [本地 CLI](../../../Platform/backend/app/cli.py) 通过隐藏输入或 `STEP_PLATFORM_ADMIN_PASSWORD` 获取密码。用户名通过 `--username`、`STEP_PLATFORM_ADMIN_USERNAME` 或交互输入提供。提升同名非管理员时更换密码、清除锁定和企业归属并递增版本，撤销旧凭证。重跑现有管理员时保留原凭证和状态。可选规则只在没有生效全局规则时初始化，规则、账号和相关审计同事务。[规则仓储](../../../Platform/backend/app/repository/rules.py)
- [前端注册](../../../Platform/frontend/src/Registration.jsx) 为登录弹窗加入试用注册和刷新验证码操作，注册成功提示五次对比和邀请码绑定入口。管理后台新增注册设置，显示数据库里的当前开关。密码、验证码与登录令牌仅在当前页面生命周期内使用。

### 自测命令

在仓库根目录使用 Windows Python 3.13 虚拟环境、本机临时 PostgreSQL、Node 24.18.0 / npm 11.16.0。

```powershell
$env:PYTHONPATH = 'Platform/backend'
$env:OPENBLAS_NUM_THREADS = '1'
$env:STEP_PLATFORM_TEST_POSTGRES_URL = 'postgresql+psycopg://postgres@127.0.0.1:56440/postgres'
$env:STEP_PLATFORM_DATABASE_URL = $env:STEP_PLATFORM_TEST_POSTGRES_URL
$python = "$env:TEMP/step-plat-001-venv/Scripts/python.exe"
& $python -m pip check
& $python -m compileall -q Platform/backend
& $python -m unittest discover -s Platform/backend/tests
npm.cmd test --prefix Platform/frontend
npm.cmd run build --prefix Platform/frontend
git diff --check
git diff --exit-code demo-v0.3.1 -- Demo/
```

在同一临时库执行 `python -m alembic -c Platform/backend/alembic.ini upgrade head` 和 `python -m app.cli init-admin --username local-admin --activate-default-rule`，CLI 密码从测试进程环境读取。通过 `python -m uvicorn app.main:app --host 127.0.0.1 --port 8019 --no-access-log` 启动后端，设置 `STEP_PLATFORM_API_TARGET=http://127.0.0.1:8019`，执行 `npm.cmd run preview --prefix Platform/frontend -- --port 4189 --strictPort`。

### 自测结果

- `SHOW server_version` 返回 `18.7`。依赖、语法、Alembic 元数据检查通过。最终后端全量 **76/76 通过**，耗时 170.178 秒，0 跳过。新增 7 项覆盖开关权限、持久化和慢哈希期间关闭、验证码篡改/过期/重放/容量/并发核销、IP 限流、脱敏、五次真实对比与邀请码升级、CLI 幂等和旧凭证撤销，以及迁移回滚。既有 Starlette TestClient 发出 HTTPX 弃用提示。
- 前端 **7/7 通过**，Vite 8.4.0 生产构建通过。真实临时库中由 CLI 创建管理员并初始化全局规则，第二次只通过用户名和密码环境变量运行时报告管理员已存在。
- 平台手写源码 77 个文件，最长 733 行，前端最长 344 行。已跟踪补丁与新增文件均通过空白检查，`Demo/` 对标签 `demo-v0.3.1` 零差异。

### 证据边界

- 浏览器冒烟使用 Codex 内置浏览器和本机临时服务，实测默认关闭提示、管理员开启、匿名 SVG 加载与刷新、关闭后匿名状态同步及管理审计。注册提交、五次真实 Worker 对比、邀请码绑定和令牌即时失效由 PostgreSQL + ASGI 用例覆盖。
- 验证码与 IP 限流以应用进程为边界。目标代理真实 IP、多进程请求路由、验证码识别强度及目标环境并发尚待验证。异步对比回归使用 Demo 自制 STEP 夹具。客户真实样本和生产部署继续由 [DEFERRED.md](../../DEFERRED.md) 跟踪。
