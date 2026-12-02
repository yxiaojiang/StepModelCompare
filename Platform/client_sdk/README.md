# STEP 客户端调用示例

两个脚本均从 `POST /api/v1/auth/token` 换取 Bearer 令牌，并通过同源 API 上传或对比。远程地址需使用 HTTPS。本机仿真地址见 [部署说明](../deploy/README.md)。

## Python

从仓库根目录运行。客户端仅依赖 HTTPX，可用已有的后端测试依赖文件安装。

```powershell
python -m pip install -r Platform/backend/tests/requirements.txt
python Platform/client_sdk/example.py --username tester upload D:/samples/part-a.step D:/samples/part-b.step
# 审核通过且模型变为已入库后，再对比查询件。
python Platform/client_sdk/example.py --username tester compare D:/samples/query.step
# 确认需要记录选中时，显式传入候选号或允许示例选中可靠榜首。
python Platform/client_sdk/example.py --username tester compare D:/samples/query.step --select-model-id 123
```

服务地址用 `--origin https://平台域名` 覆盖。Python 校验系统信任链，也可以用 `--ca-file` 加载额外的 CA PEM 证书。只需处理异步接口时，可以用 `--mode async` 强制测试 `202`。

## PowerShell 7

```powershell
./Platform/client_sdk/example.ps1 -Action Upload -Username tester -File 'D:/samples/part-a.step','D:/samples/part-b.step'
# 在管理后台审核，等待已入库。
./Platform/client_sdk/example.ps1 -Action Compare -Username tester -File 'D:/samples/query.step'
./Platform/client_sdk/example.ps1 -Action Compare -Username tester -File 'D:/samples/query.step' -SelectBest
```

`-Origin` 可覆盖服务地址，TLS 使用操作系统证书库。系统管理员可以用 `--enterprise-id` 或 `-EnterpriseId` 指定企业。企业账号使用自己的企业归属。

脚本会提示隐藏输入密码。自动化调用也可从当前进程环境读取 `STEP_PLATFORM_CLIENT_PASSWORD`，使用后清除该环境变量。令牌在请求头传输，脚本关闭自动跳转。请用有上传权限的企业账号演示上传。

## 如何读取结果

1. 批量上传返回 HTTP `202`，逐项检查 `accepted`、`skipped_duplicates` 和 `rejected`。待审核件需由管理员通过并在台账显示「已入库」后才能成为候选。
2. 混合模式返回 `200` 时直接读取结果。返回 `202` 时，按响应的 `Retry-After` 间隔对指定任务继续发起 `GET`。脚本默认最多轮询 240 秒。超时后可用同一账号查询报出的任务号，服务器仍会处理已经接受的任务。收到 `503 QUEUE_FULL` 时应等待容量恢复。
3. `candidates` 是通过门禁的候选，`needs_review_items` 需人工复核。只有显式指定选中参数才调用 `/select`。返回 `selected: false` 表示本任务已经记录过该候选。评分只用于检索与差异辅助，工程采用由工程负责人确认。
