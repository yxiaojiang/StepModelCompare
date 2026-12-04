# STEP-SIM-006 Step 6 归档索引

- **任务与分支** `STEP-SIM-006` Step 6，`apple-ui`，2026-12-04。
- **独立审核** 第 1 轮 `APPROVED`，无 P0/P1/P2 问题。STEP-SIM-006 六步全部闭环。
- **交付** 统一对比超时默认值，对 3,000 和 30,000 件合成特征压测粗排、跨进程载荷、待复核发布及轮询。三条排序路径逐项一致。
- **治理事项** 30,000 件默认规则粗排超过 5 秒门槛，仅 D3 缺项时轮询约 31.04 MB，继续跟踪 `SIM-006-P3B-FOLLOWUP`。
- **证据边界** 本机合成特征、定值几何回调、回环 FastAPI、隔离 PostgreSQL 和 Edge。客户样本与目标部署环境由阶段 1、4 验收。

## 原始记录

- [批准时的状态](STATUS.md)
- [第 1 轮独立审核](REVIEW.md)
- [第 1 轮实施与自测](IMPLEMENTATION.md)
- [归档时的延期项快照](DEFERRED.md)

## 关联资料

- [Step 5 独立审核归档](../2026-12-04_STEP-SIM-006-Step5_可选可靠榜最低分/INDEX.md) · [历步归档索引](../INDEX.md)
- [详细开发设计文档](../../../Docs/STEP模型相似度对比与检索系统详细开发设计文档.md) · [压测脚本](../../../Platform/backend/scripts/benchmark_large_library.py)
- [当前计划](../../../.claude/Plan.md) · [有效延期项](../../DEFERRED.md#step-sim-006-大库治理跟踪项)

## 检索关键词

P3-b、超时参数、ranking.json、30,000 件、FastAPI、PostgreSQL、待复核体积。
