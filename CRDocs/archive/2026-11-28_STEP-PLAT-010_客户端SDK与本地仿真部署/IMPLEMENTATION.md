# 执行者实施与自测交接记录

## STEP-PLAT-010 第 1 轮 · 2026-11-28

实施分支 `feat/platform-v1`，基线 `2810138`。[STEP-PLAT-009 独立审核归档](../../archive/2026-11-28_STEP-PLAT-009_公开注册防刷与管理员初始化/INDEX.md)。

### 实施

- [Python 与 PowerShell 客户端](../../../Platform/client_sdk/README.md) 从令牌端点登录，流式发送 `files[]` 批量待审和 `file` 查询件。混合 `200` 直接读取结果，`202` 按同任务 `Location` 和 `Retry-After` 在限时内轮询。显式选择时提交候选 ID。远程连接校验 TLS，客户端不跟随重定向。
- [仿真启动和探活](../../../Platform/deploy/README.md) 构建 Vite 产物、校验 Nginx 配置、迁移 PostgreSQL，再启动常驻队列与同源代理。停机先关闭代理，再通知后端退出。[Nginx 模板](../../../Platform/deploy/nginx.conf.template) 配置请求体上限、无 Authorization 表单专用限流和并发限制、读超时、真实 IP 头覆盖和 TLS 证书参数。Uvicorn 只信任本机代理。
- [查询清理](../../../Platform/deploy/cleanup_queries.py) 默认干跑，扫描受控查询键，按完成时间和文件修改时间判定保留期，保留排队、运行和模型引用，跳过链接或变化文件。查询文件登记从封存到入队提交持 PostgreSQL 事务级共享锁，清理批次尝试独占锁后重新查询引用并校验文件身份。清理不会修改数据库历史。[事务锁](../../../Platform/backend/app/db/query_storage.py) · [上传入口](../../../Platform/backend/app/workflow_api.py)
- [操作帮助](../../../Docs/STEP平台操作帮助.md) 更新管理员初始化、企业和邀请码、注册设置、台账审核、客户端和本机仿真步骤。

### 验证命令

在仓库根目录使用 Windows、Python 3.13.14、Node 24.18.0、Nginx 1.31.10、独立本机 PostgreSQL 18.7。测试数据库地址通过 `STEP_PLATFORM_TEST_POSTGRES_URL` 提供，部署设置使用独立模型卷。

```powershell
$env:PYTHONPATH = (Resolve-Path Platform/backend).Path
$env:OPENBLAS_NUM_THREADS = '1'
python -m pip check
python -m compileall -q Platform
python -m unittest discover -s Platform/backend/tests -p test_workflow_api.py -k query_retention -v
python -m unittest discover -s Platform/backend/tests
npm.cmd test --prefix Platform/frontend
npm.cmd run build --prefix Platform/frontend
./Platform/deploy/local.ps1 Start -Python $python -Nginx $nginx -Runtime $runtime -Port 8189 -BackendPort 8019 -FormLimit 1000000
./Platform/deploy/local.ps1 Health -Runtime $runtime
./Platform/deploy/local.ps1 Stop -Runtime $runtime
git diff --check
git diff --exit-code demo-v0.3.1 -- Demo/
```

### 实测结果

- 后端真实 PostgreSQL 全量 **77/77 通过**（197.415 秒，0 跳过），Alembic 无未生成迁移。新增 CLI 集成用例复测共享登记锁占用时跳过、干跑零删除、已终结与孤立查询文件清理、保留排队/运行/近期终结文件和模型原件、重复执行幂等。既有 Starlette TestClient 仍发出 HTTPX 弃用提示。
- 前端 **7/7 通过**，Vite 8.4.0 生产构建通过。PowerShell 两个脚本的语法检查、Python 编译和依赖检查通过。
- 手写源码共 81 个文件，最长 777 行，低于 1000/1500 行门禁。归档与交接链接、`git diff --check` 和 `Demo/` 冻结检查通过。仿真代理、后端和测试库均已停止。
- Python 和 PowerShell 各上传两件进入 `PENDING`。用已入库的自制样件验证两客户端各一次混合提交即时 `200`、异步提交 `202` 后轮询到 `DONE`，四次选中回传均返回 `selected=true`。
- 最终代理配置通过 `nginx -t`。通过回环代理检查首页、`/health`、缺失静态资源 `404`。测试运行限额为 Bearer 12,000,000 字节、无头表单 1,000,000 字节，两档各返回 `413`。无头表单突发超过配置返回 `429`，合法旧式表单可提交并完成对比，无效 Bearer 返回 `401`，敏感 URL 参数返回脱敏 `400`。代理内部路径无法直接访问。
- 浏览器用 Playwright Core 1.65.1 启动本机安装的 Chrome 与 Edge。经最终 Nginx 配置对两个浏览器分别验证管理员启停注册、匿名 SVG 加载和刷新、企业上传 `202/PENDING`、管理员批量通过、台账变为已入库、工作台轮询完成、查询件及候选件 GLB 文件头、D5 详情、三维叠加和选中回传。两个浏览器均以 SwiftShader 提供软件 WebGL，流程无页面异常和意外 HTTP 错误。

| 浏览器 | 实测版本 | 从点击对比到预览、叠加和选中完成 | 全流程 |
| --- | --- | ---: | ---: |
| Chrome | 158.0.8127.37 | 21.280 秒 | 35.807 秒 |
| Edge | 158.0.4370.45 | 17.163 秒 | 27.428 秒 |

### 证据边界

- 浏览器注册检查覆盖开关与验证码展示刷新。实际注册提交、五次配额和邀请码升级沿用 PostgreSQL + ASGI 回归。几何数据使用 Demo 自制 STEP。
- 启停与浏览器实测使用本机 HTTP 回环。HTTPS 证书挂载、现场代理真实 IP、目标多进程限流、整机并发及办公机 GPU 按 [延期清单](DEFERRED.md) 在目标环境完成。客户原件、保留期和容量告警待签认。
