# 当前独立代码审核记录

## STEP-SIM-006 Step 5 · 第 1 轮独立审核 · 2026-12-04

- **结论**：`APPROVED`（`STEP-SIM-006` Step 5 范围全部闭环，无未解 P0/P1/P2，可进入 Step 6）
- **审核分支与范围**：`apple-ui` 分支，限定 `STEP-SIM-006` Step 5（后端规则/精排/迁移/接口、前端规则页与结果页、三份文档同步、Step 4 归档完整性及本轮 CRDocs 交接）。

### 问题清单

本轮未发现 P0、P1 或 P2 问题。

### 独立核对与实测证据

1. **后端规则、精排、迁移与接口核对（通过）**
   - **规则与回滚兼容**（`rule.py:47`、`repository/rules.py:42, 93`）：`ComparisonRule` 新增 `min_reliable_score: FiniteFloat | None = Field(default=None, ge=0, le=100)`；写入 `missing_policy_json` 与生成 `rule_record` 快照时均使用 `exclude_none=True`，未启用时省略该键，保证旧版校验器回滚不报 `RULE_INVALID`。
   - **精确剪枝完整分支**（`ranking.py:41-48, 82-96`）：未启用时返回 `below_min_score_count=None` 且行为与现状一致；启用后用 `bisect_right(work, -minimum, key=lambda row: -row[0])` 精确剔除严格 `< minimum` 的尾段（保留 `upper == minimum`），D5 权重为 0 时同样跳过低分 `refine` 且达标件照常走独立门禁；精排后未过门禁照常进 `needs_review`，过门禁但 `similarity_score < minimum` 合并计入 `below_min_score_count`；`termination` 严格维持原有三值。`benchmark_compare_d5.py:364` 显式移除 `min_reliable_score` 保护全量基准。
   - **可回滚迁移与接口透出**（`models.py:210`、`0005_compare_job_below_min_score.py`、`quota.py`、`trial_job.py:95`、`compare_history.py:42`）：新增可空非负整数列 `below_min_score_count` 及检查约束 `ck_compare_jobs_below_min_score_count`，试用与企业发布事务均落库并由 `read_comparison` 透出。

2. **前端与文档核对（通过）**
   - `RulesPage.jsx:70-76`、`platform-forms.js:32-44`：新增可留空「可靠榜最低分（0–100）」输入框与固定提示文案，历史缺键映射为受控空字符串 `""`，清空提交 `null`（0 与小数正常保留）。
   - `results.jsx:124-133`：仅在 `below_min_score_count > 0` 时展示「另有 N 件低于最低分未列出」，无可靠候选时文案清晰切换为「暂无可靠候选。」。
   - 三份文档（《详细开发设计文档》第 3.4/7.1 节、《评判逻辑与判断标准说明》第 4.2/4.3 节及《详细开发计划》）已同步第 5 类归因 `below_min_score` 并保留在找回总分母中。

3. **独立复跑实测证据（全部通过）**
   - **后端定向与 SQLite 迁移单测**：`Deploy/venv` 运行 `python -m unittest -v tests.test_ranked_compare tests.test_database tests.test_alignment_d5`，27 项通过（12 项 PG 并发测试因未设环境跳过），覆盖 75 组穷举对照、边界、D5=0、K 截断、SQLite 外键升降级及 D5 10 项红线。
   - **真实 PostgreSQL 0005 迁移升降级**：在临时隔离库 `step_audit_s5_tmp`（测后立即销毁）独立运行 `tests.test_database.PostgresTests.test_minimum_score_migration_preserves_existing_results`，`0.739 s` 通过，验证历史空值、允许 0、拒绝负数、原结果可回滚。
   - **前端单测与生产构建**：`Platform/frontend` 下 `npm.cmd test` **10/10 通过**，`npm.cmd run build` 生产构建成功（`337 ms`）。
   - **工程门禁与归档**：`compileall` 退出码 `0`；手写源码 92 个文件最高 `893` 行（`< 1000` 预警线）；`git diff --check` 与 `git diff --exit-code -- Demo/` 均通过；Step 4 归档目录与索引完整；本轮未修改任何业务代码。

### 验证边界

- 独立复核覆盖后端单测、真实 PostgreSQL 0005 迁移升降级、前端单测与 Vite 构建；客户真实 STEP 找回率（含 `below_min_score` 归因占比）、目标部署环境并发压测与同步 P95 仍待后续阶段验证。

### 下一步提示词（进入 Step 6，发给执行者）

```text
STEP-SIM-006 Step 5 已独立审核通过（APPROVED）。请先按 CRDocs/README.md 归档 Step 5 活动记录，再按 .claude/Plan.md 的 Step 6 实施超时参数统一与 P3-b 大库规模压测：
1. 依据 Step 4 空载复测结果（含 spawn+import 约 1.2 s 与复杂件裕量），核对并统一 Platform/backend/app/config.py 默认值与 Docs/STEP模型相似度对比与检索系统详细开发设计文档.md 第 7.2 节的 compare_job_timeout、reaper_ttl（严格满足 > queue_wait_timeout + compare_job_timeout + 30s）与 K 规划值；
2. 新增合成特征压测脚本 Platform/backend/scripts/benchmark_large_library.py，在 3,000 件与 30,000 件规模下实测：
   - ranking.json 文件体积、序列化与跨进程反序列化耗时；
   - 粗排打分耗时，并对比「主进程粗排（含并发 FastAPI 响应延迟评估 GIL 影响）」与「子进程粗排 + 仅序列化已启用维度裁剪载荷」两种方案（均须保证 results、needs_review、termination、max_untested_upper、refined_count 与现状逐项一致）；
   - 仅启用可选维度（如 D3）时 needs_review 批量落库行数、SQL 耗时与轮询 JSON 响应体积；
3. 记录压测结论与治理门槛判断，跑通单测、compileall、行数门禁与 git diff --check 后写入 IMPLEMENTATION.md 并将 STATUS.md 置为 READY_FOR_REVIEW。
```
