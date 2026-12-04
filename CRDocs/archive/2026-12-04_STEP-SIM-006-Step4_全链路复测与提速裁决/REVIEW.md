# 当前独立代码审核记录

## STEP-SIM-006 Step 4 · 第 1 轮独立审核 · 2026-12-04

- **结论**：`APPROVED`（`STEP-SIM-006` Step 4 范围全部闭环，同意收尾本话题提速部分并进入 Step 5，无未解 P0/P1/P2）
- **审核分支与范围**：`apple-ui` 分支，限定 `STEP-SIM-006` Step 4（三版本空载复测数据核对、混合同步/跑满 $K$ 证据核查、提速裁决口径、Step 3 归档完整性及本轮 CRDocs 交接）。

### 问题清单

本轮未发现 P0、P1 或 P2 问题。

### 独立核对与实测证据

1. **审核者独立空载 39 件复跑（通过）**
   - 在无并发重任务争抢下单独复跑当前版本 39 件基准（对照 Step 1 第 2 轮独立审核基线 `step-sim-006-audit-r2-baseline-39.json`）：
     - 退出码 `0`，`changed_candidates=[]`、`ranking_equal=True`（`1e-9` 容差），`Deploy/vault` 180 个文件零变化（`vault_diff=0`）；
     - 单候选精排中位 **`1.607 s`**（32 个跳过件中位 **`1.519 s`**，最大 `3.394 s`），稳定落在 `1.4–1.7 s` 目标预期区间；
     - 39 次精排总耗时 **`71.134 s`**，其中 AABB `closest` **`64.660 s`（90.90%）**，Python 侧余量 **`6.474 s`（9.10%）**；`closest_calls = 1,444`，`mirror_runs = 6`，`actual_skips = 32`（82.1% 占全量 / 84.2% 占原 38 次镜像）；
     - 含冷/热两次 OCCT 提取的基准总耗时 **`74.223 s`**（`spawn = 0.192 s`，`import = 0.999 s`），较 Step 1 同机基线 `125.630 s` 下降 `40.9%`。

2. **执行者原始证据目录抽检（一致）**
   - 核对 `%TEMP%/step-sim-006-step4-20261204/` 下 `step1-39.json`（`align_total=122.345 s`、`bench_total=125.630 s`）、`step2-39.json`（`75.831 s` / `79.070 s`）、`step3-39.json`（`71.951 s` / `75.153 s`）、`compatibility.json` 与 `api.json`，与 `IMPLEMENTATION.md` 所列数值及口径完全一致。

3. **提速裁决独立复核（同意收尾，进入 Step 5）**
   - 约 600 面级不相似候选单件中位耗时已降至 `1.58–1.61 s`（落在 `1.4–1.7 s` 预期内），且剩余精排时间 `90.7%–90.9%` 集中在底层 `libigl` AABB 查询，单线程 Python 侧空间已基本耗尽；
   - 混合同步与跑满 $K$ 实测表明：相似件填满名额触发精确剪枝时可在 `25 s` 内返回 `200`；未填满可靠榜或跑满 `K=50` 时安全转 `202` 轮询并在 `74–89 s` 内完成发布与单次试用结算（远低于 `300 s` 超时与 `391 s` 预占回收）；
   - 同意按 `STEP-SIM-006` 裁决口径**结束本话题提速部分，直接推进 Step 5（P3-a）**；若后续客户真实样本实测仍有大幅降时需求，另立等价并行话题（先实测 `libigl` Python 绑定 GIL 释放与 OCCT 池核分配），不重提 P2-b。

4. **工程门禁与归档检查（通过）**
   - Step 3 活动记录已完整归档至 [Step 3 归档](archive/2026-12-04_STEP-SIM-006-Step3_活跃初值批量查询与兼容求解/INDEX.md) 并登记 [archive/INDEX.md](archive/INDEX.md)；
   - `compileall` 退出码 `0`、`git diff --check` 通过、本轮未修改任何业务代码与冻结的 `Demo/` 目录。

### 验证边界

- 性能与混合同步裁决基于本机 Windows 39 件部署库（600 面级）及含 15 条复用几何的 `K=50` 隔离库空载实测；客户真实 STEP 样本集、不同复杂度模型、并发负载与目标部署环境同步 P95 仍待后续阶段验证。

### 下一步提示词（进入 Step 5，发给执行者）

```text
STEP-SIM-006 Step 4 已独立审核通过（APPROVED），本话题提速部分正式收尾。请先按 CRDocs/README.md 归档 Step 4 活动记录，再按 .claude/Plan.md 的 Step 5 实施第 3 档 P3-a（可选可靠榜最低分 min_reliable_score）：
1. 规则与向后兼容存储（rule.py、repository/rules.py）：ComparisonRule 新增 min_reliable_score: FiniteFloat | None = Field(default=None, ge=0, le=100)；写入 missing_policy_json 时若为 None 则省略该键，确保旧代码回滚不报 RULE_INVALID；
2. 精排剪枝完整分支（ranking.py）：None 时 100% 保持现状；启用后精排前严格 < 剪枝（upper < min_reliable_score 停止遍历），D5 权重为 0 时同样精确淘汰不跑 refine；精排后过门禁但 total < min_reliable_score 合并计入 below_min_score_count（不进可靠榜也不进待复核）；termination 保持三值不变；
3. 数据库可回滚迁移与接口透出（models.py、0005_compare_job_below_min_score.py、quota.py、trial_job.py、compare_history.py）：compare_jobs 新增可空非负整数列 below_min_score_count（NULL 表示未启用）并落库透出；
4. 前端（RulesPage.jsx、results.jsx 及单测）：增加可留空输入框与固定提示（历史缺键映射为受控空串 ""，提交空串还原为 None），结果页展示轻量提示「另有 N 件低于最低分未列出」；
5. 同步更新设计文档第 3.4/7.1 节与对客评判说明第 4.2/4.3 节（第 5 类归因 below_min_score 留在找回总分母），补齐 Alembic 升降级与精确剪枝穷举对照单测，跑通后端全量单测、前端单测+构建、compileall、行数门禁与 git diff --check 后写入 IMPLEMENTATION.md 并把 STATUS.md 置为 READY_FOR_REVIEW。
```
