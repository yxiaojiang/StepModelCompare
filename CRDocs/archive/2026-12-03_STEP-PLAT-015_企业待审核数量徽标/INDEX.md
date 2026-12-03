# STEP-PLAT-015 归档索引

- **任务编号** `STEP-PLAT-015`
- **日期与分支** 2026-12-03，`apple-ui`
- **轮次** 第 1 轮 `REJECTED`，第 2 轮独立复审 `APPROVED`。
- **最终结论** `PLAT-015-P1-1`、`PLAT-015-P1-2` 与 `PLAT-015-P2-1` 均为 `RESOLVED`。
- **范围** 管理员企业列表返回 `pending_total`，企业选择器显示待审核徽标。后台活动且页面可见时每 5 秒更新企业列表，按令牌隔离快照并处理登录过期，台账审核、直传及手动刷新后同步重查两处计数。
- **部署复核** 归档时前端 8 项单测通过，生产构建成功。已同步本机 `Deploy/frontend` 的入口与 4 个构建资源，5 个文件的 SHA-256 均与 `Platform/frontend/dist` 一致。本机 Nginx 当时未运行，验证范围为静态文件。
- **证据边界** 后端证据来自本机临时 PostgreSQL 与合成台账，浏览器证据来自 Edge/Playwright 与模拟 API。客户真实 STEP 样本和目标部署环境仍按 [有效延期项](../../DEFERRED.md) 验收。

## 原始记录

- [批准时的状态](STATUS.md)
- [两轮独立审核](REVIEW.md)
- [两轮实施与自测](IMPLEMENTATION.md)
- [归档时的延期项快照](DEFERRED.md)

## 检索关键词

企业待审核数量、`pending_total`、企业选择器、`useEnterprises`、5 秒轮询、令牌快照、`401` 登出、台账联动刷新。
