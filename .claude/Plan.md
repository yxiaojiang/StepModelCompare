# 当前待推进工作：STEP 模型对比精排性能与大库扩展详细优化计划

**依据决定**：`STEP-SIM-006`（2026-12-03，`ADOPTED`） · [方案说明文档](../Docs/STEP模型对比精排性能与大库扩展方案说明.md) · [详细优化计划](../Docs/STEP模型对比精排性能与大库扩展详细优化计划.md) · [归档提案](../PlanDocs/STEP-SIM-006/PROPOSAL.md) · [独立复审](../PlanDocs/STEP-SIM-006/REVIEW.md)
**适用范围**：`Platform/` 正式平台后端、数据库迁移、前端规则/结果页及文档同步（当前分支 `apple-ui`）；**严禁改动冻结的 `Demo/` 目录**。
**审查门禁**：以下每一步均按 `CRDocs/README.md` 执行独立代码审查（`READY_FOR_REVIEW` → `APPROVED`），通过语法检查、单测、单文件行数上限（1000 预警 / 1500 硬上限）及 `git diff --check` 后再进入下一步。

---

## Step 1：固化全链路分段基准脚本 + 增补简并对称红线单测

- **目标**：建立可重复、基于真实 `d6_obb` 的性能与判定基线，同时把主惯性矩简并 $C_2$ 对称件纳入自动化回归红线，作为后续所有 D5 改动的安全基准。
- **涉及文件**：
  - 新增 `Platform/backend/scripts/benchmark_compare_d5.py`（只读基准脚本，不改数据库与缓存）
  - 修改 `Platform/backend/tests/test_alignment_d5.py`
- **具体任务**：
  1. 编写分段基准脚本：读取真实模型特征 `d6_obb`（及 `d2_volume`、`d4_surface`、`topology`）与对应 `.npz` 网格，按阶段打点统计：
     - 查询件 OCCT 解析耗时；
     - Windows 计算子进程 `spawn` + 依赖导入耗时；
     - 候选载荷 `ranking.json` 序列化/反序列化与粗排耗时；
     - `align_surfaces` 内 `closest`（AABB 查询）与 Python 侧各自耗时、总耗时；
     - 逐件输出判定快照（`needs_review`、`review_reason`、`unique_poses`、`accepted_poses`、`disagreements` 条数、双向 RMS/P95/Max、姿态矩阵），支持新旧版本逐件比对；
     - 统计真实 B-Rep 特征下 P2-a 的预计跳过比例。
  2. 在 `tests/test_alignment_d5.py` 增补「主惯性矩简并 $C_2$ 中心对称方形法兰（$I_{xx} = I_{yy}$，候选绕法向旋转 $25^\circ\text{–}40^\circ$）」单测，断言 `review_reason == "SYMMETRY_AMBIGUITY"`、`accepted_poses >= 2` 且 `scene_matrix is None`。若现行算法未通过，按独立发现如实上报，不为通过而放宽测试。
- **验收标准**：
  - 基准脚本在 `Deploy/venv` 与 `Platform/backend` 下可复现运行并输出完整基线报告；
  - `pytest Platform/backend/tests/test_alignment_d5.py` 全绿（含新增简并对称红线）。

---

## Step 2：实施第 2 档 P2-a —— 镜像诊断条件触发（核心提速，预计减半）

- **目标**：在不影响可靠榜与手性安全门禁的前提下，跳过明显异形闭合件的无意义 24 初值左手系镜像 ICP，将不相似候选耗时压降约一半。
- **涉及文件**：
  - 修改 `Platform/backend/app/geometry_engine/alignment_d5.py`
  - 修改 `Platform/backend/tests/test_alignment_d5.py`
- **具体任务**：
  1. 扩展 `_Surface` 与 `prepare_surface`：从同一 `payload` 读取 `d2_volume`（`volume_available`、`volume_mm3`）、`d4_surface`（`total_area_mm2`）、`d6_obb`（`dims_sorted_mm`）与 `topology`（`is_open_shell`），整理为只读不变量字段；**字段缺失时标记为不可比较，不抛 `ValueError`**，确保现有测试与调用方完全兼容。
  2. 实现保守跳过判定：
     - 右手系存在合格姿态（`accepted` 非空）或已判对称歧义（`disagreements` 非空）→ **按现状执行，绝不跳过**；
     - 右手系无合格姿态，但任一方不满足「可比较」条件（`volume_available == True`、`is_open_shell == False` 且体积、面积、OBB 三边齐全为正）→ **保守必跑镜像诊断**；
     - 右手系无合格姿态且双方可比较 → 逐项计算 `volume_mm3`、`total_area_mm2` 与 `dims_sorted_mm` 相对差；任一项超容差（初值 `0.20`）时跳过镜像 ICP，置 `review_reason = "ALIGNMENT_FAILED"`、`mirror_diagnostic = None`、`mirror_skip_reason = "INVARIANT_MISMATCH"`；
     - **简并主轴保护（复审注意点 1）**：当任一方 `dims_sorted_mm` 存在相邻边长接近（可能 $I_1 \approx I_2$ 导致主轴旋转 $45^\circ$ 使 OBB 边长产生最高 $29.3\%$ 差异）时，对 `dims_sorted_mm` 放宽容差（如 `0.45`）或仅用轴无关的体积与面积判定跳过，避免误降级方形/近立方体左右镜像件的 `HANDEDNESS_MISMATCH` 标签。
  3. 保持 `mirror_diagnostic: dict | None` 结构不变，新增独立内存返回键 `mirror_skip_reason: str | None`（未跳过时为 `None`），**不写入数据库**。
  4. 补充 3 条回归单测：
     - 一方开壳的镜像对不跳过且仍判 `HANDEDNESS_MISMATCH`；
     - 不变量明显不同的闭合件跳过，且 `mirror_diagnostic is None`、`mirror_skip_reason == "INVARIANT_MISMATCH"`、`review_reason == "ALIGNMENT_FAILED"`；
     - `payload` 缺少不变量字段时不报错、不跳过。
- **验收标准**：
  - `test_alignment_d5.py`（含 `test_mirror_and_split_surface`、Demo 镜像/重导出样例、简并对称红线及新增 3 条单测）全部通过；
  - 运行 Step 1 基准脚本，确认本机 39 件库跳过比例与单候选耗时显著下降，且可靠榜判定零变化。

---

## Step 3：实施第 1 档 P1-a —— 活跃初值批量查询与 Python 侧等价向量化

- **目标**：在不改变任何判定结果的前提下，消除 Python 循环中的重型对象开销（预计再省约 `0.2 s/候选`），并为未来另立话题做等价并行铺平数据结构。
- **涉及文件**：
  - 修改 `Platform/backend/app/geometry_engine/alignment_d5.py`
  - 修改 `Platform/backend/tests/test_alignment_d5.py`
- **具体任务**：
  1. **活跃初值掩码**：每轮迭代仅对尚未触发 `_STOP_MM`（`0.0001 mm`）早停的活跃初值计算对应点与更新姿态，已收敛初值退出，不多跑额外迭代；每个初值仍独立按方向执行 90% 截尾（`argpartition`）。
  2. **活跃初值批量查询（`< 10,000` 点边界）**：每轮将活跃初值的前向点拼成一次 `query.closest`，反向点拼成一次 `candidate.closest`；`_fit_rms` 的 24 组姿态同样合并查询；全表面 7,728 点双向精算合并时严格分块在 `10,000` 点以下，**不跨过 `libigl` 隐式多线程阈值**。
  3. **批量 SVD 定秩求解**：将活跃初值雅可比堆叠为 `(N, 576, 6)` 调用 `np.linalg.svd(full_matrices=False)`，按 `s > 1e-8 * s_max` 定秩（与 `lstsq(rcond=1e-8)` 数学等价；严禁改用条件数平方的 6×6 法方程），不满秩初值逐个回退现有点到点 SVD 分支。
  4. **旋转与姿态角向量化**：
     - `Rotation.from_rotvec` 改为纯 NumPy 批量 Rodrigues 闭式旋转矩阵；
     - `_pose_distance` 改为 $\theta = \operatorname{atan2}\!\left(\tfrac12\lVert\operatorname{vee}(R - R^{\mathsf T})\rVert,\ \tfrac12(\operatorname{tr}R - 1)\right)$（$R = R_a R_b^{\mathsf T}$），确保 `0.05°` 预筛小角度下的双精度准确度。
- **验收标准**：
  - `test_alignment_d5.py` 及全套后端单测通过；
  - 用 Step 1 基准脚本对 39 件库及对称/镜像样例逐件比对新旧 `align_surfaces` 输出：判定字段（`needs_review`、`review_reason`、`unique_poses`、`accepted_poses`、`disagreements` 条数）**100% 一致**；姿态矩阵与双向 RMS/P95/Max 差值 `<= 1e-9`（若个别样例因截尾边界并列超出，逐例核实来源后附入 `CRDocs/IMPLEMENTATION.md`）。

---

## Step 4：全链路复测与提速裁决

- **目标**：用真实 `d6_obb` 与全流程分段打点验证 P2-a + P1-a 的实际效果，决定本话题提速部分是否收尾。
- **具体任务**：
  1. 在 `Deploy/venv` 运行 Step 1 基准脚本，汇总优化前后对比数据：单候选耗时（目标预期 600 面不相似件约 `1.4–1.7 s`）、39 件全跑耗时、`closest` vs Python 占比及镜像跳过率。
  2. 按 `STEP-SIM-006` 裁决口径判断：
     - 若满足工程使用（有相似件命中剪枝可在 `sync_wait_timeout = 25s` 内返回，跑满 $K$ 安全走 `202` 轮询），本话题提速部分结束，直接进入 Step 5；
     - 若仍需进一步大幅提速，**另立新话题评估等价并行**（先实测 `libigl` Python 绑定是否释放 GIL 及与入库 OCCT 池的核心分配），**不重提 P2-b**。

---

## Step 5：实施第 3 档 P3-a —— 可选可靠榜最低分 `min_reliable_score`

- **目标**：在不破坏精确剪枝无漏检保证的前提下，允许按规则启用「可靠榜最低分」门槛，使库内无相似件时可提前精确剪枝并透明告知用户与验收统计。
- **涉及文件**：
  - 后端规则与精排：`Platform/backend/app/compare/rule.py`、`ranking.py`、`trial_job.py`
  - 持久化与迁移：`Platform/backend/app/db/models.py`、`Platform/backend/alembic/versions/0005_compare_job_below_min_score.py`（可回滚）、`app/repository/rules.py`、`quota.py`、`compare_history.py`
  - 前端：`Platform/frontend/src/RulesPage.jsx`、`results.jsx`（及对应前端测试）
  - 后端单测：`Platform/backend/tests/test_ranked_compare.py`、`test_database.py`、`test_workflow_api.py`
  - 基线与对客文档：`Docs/STEP模型相似度对比与检索系统详细开发设计文档.md`（第 3.4、7.1 节）、`Docs/STEP模型相似度评判逻辑与判断标准说明.md`（第 4.2、4.3 节）
- **具体任务**：
  1. **规则校验与向后兼容存储**：
     - `ComparisonRule` 新增 `min_reliable_score: FiniteFloat | None = Field(default=None, ge=0, le=100)`；
     - `repository/rules.py` 写入 `missing_policy_json` 时，**当 `min_reliable_score is None` 时省略该键**，确保回滚旧代码时不会因 `extra="forbid"` 令默认规则读出 `RULE_INVALID`。
  2. **精排剪枝与完整分支（`ranking.py`）**：
     - 未启用（`None`）时行为与现状 100% 一致；
     - 启用后：精排前按严格 `<` 剪枝（`upper < min_reliable_score` 停止遍历，不跑 D5；同分 `model_id` 规则仅用于满榜下限，不用于 `min_reliable_score`）；`D5` 有效权重为 `0` 时同样精确淘汰低于下限候选，不跑 `refine`；
     - 精排后通过安全门禁但 `card.total() < min_reliable_score` 的候选不进入可靠榜也不写入待复核，与精排前被剪候选合并计入 `below_min_score_count`（未通过安全门禁的候选照常进待复核）；
     - `termination` 严格保持 `'exact_pruned' / 'truncated_by_k' / 'exact_no_d5'` 三值不变。
  3. **数据库迁移与接口透出**：
     - `compare_jobs` 新增可空整数列 `below_min_score_count`（`NULL` 表示未启用，附加非负检查约束，提供 `upgrade()`/`downgrade()` 可回滚迁移）；
     - `quota.py`（`_publish`）、`trial_job.py` 与 `compare_history.py`（`read_comparison`）落库并返回 `below_min_score_count`。
  4. **前端规则页与结果页**：
     - `RulesPage.jsx` 增加可留空的「可靠榜最低分（0–100）」输入框，旁附固定提示：「启用后，上界低于该分的候选不做三维配准，因此左右镜像件等也不会出现在『待复核』中。」；**载入历史规则缺该键时映射为受控空字符串 `""`，提交空字符串还原为 `None`**（复审注意点 2）；
     - `results.jsx` 当 `below_min_score_count > 0` 时展示轻量提示「另有 N 件低于最低分未列出」。
  5. **验收分母与文档同步**：
     - 同步更新设计文档第 3.4/7.1 节与对客《评判逻辑与判断标准说明》第 4.2/4.3 节：明确将精排前/精排后低于 `min_reliable_score` 的预登记正例保留在找回总分母中，作为第 5 类归因 `below_min_score`；
     - 补齐 Alembic 升降级单测、精确剪枝穷举对照单测（含 `upper == min_reliable_score` 边界、精排后掉分、D5=0、旧规则兼容回滚）及前端单测。
- **验收标准**：
  - 后端全量单测（含真实 PostgreSQL 迁移升降级测试）与前端单测 + 生产构建全绿；
  - `min_reliable_score = None` 时既有全部测试零改动通过。

---

## Step 6：超时参数统一与 P3-b 大库规模压测

- **目标**：消除代码与设计文档的参数不一致，摸清 3,000 / 30,000 件规模下的应用层放大与粗排瓶颈，为后续是否立项治理提供实测依据。
- **涉及文件**：
  - 修改 `Platform/backend/app/config.py`
  - 修改 `Docs/STEP模型相似度对比与检索系统详细开发设计文档.md`（第 7.2 节）
  - 新增 `Platform/backend/scripts/benchmark_large_library.py`（合成特征压测脚本）
- **具体任务**：
  1. 依据 Step 4 复测结果（含 `spawn` 约 `1.21 s` 与复杂件裕量），统一 `config.py` 默认值与设计文档第 7.2 节的 `compare_job_timeout`、`reaper_ttl`（严格满足 `> queue_wait_timeout + compare_job_timeout + 30s`）与 $K$ 规划值。
  2. 编写合成特征压测脚本，在 **3,000 件** 与 **30,000 件** 规模下实测：
     - `ranking.json` 文件体积、序列化与跨进程反序列化耗时；
     - 粗排打分耗时，并对比「主进程粗排（同时测 FastAPI 并发 API 响应延迟以评估 GIL 影响）」与「子进程粗排 + 仅序列化已启用维度裁剪载荷」两种方案（均须保证 `results`、`needs_review`、`termination`、`max_untested_upper`、`refined_count` 与现状逐项一致）；
     - 仅启用可选维度（如 D3）时 `needs_review` 批量落库行数、SQL 耗时与轮询 JSON 响应体积。
  3. 记录压测结论：若任一项超过同步预算的 20% 或响应体超过前端可承受规模，另立话题按「先应用层治理，后 PostgreSQL 列/JSONB 表达式索引硬过滤（不引入 pgvector）」顺序推进。

---

## 既有平台外部依赖待办（持续跟踪，完整计划见 [详细开发计划](../Docs/STEP模型相似度对比与检索系统详细开发计划.md)）

1. **阶段 1 客户样本盘点与契约签认**：获取客户 20–50 件真实 STEP 和服务器清单，运行盘点脚本，校准 P2-a `0.20` 容差、简并对称件占比、`min_reliable_score` 默认值、同步 P95 分口径考核，签认规则、超时与容量、正例集、验收门槛及唯一首期部署目标（Linux Docker / Windows Server）。
2. **阶段 4 目标环境联调验收与对客收尾**：阶段 1 冻结后落实 HTTPS、真实 IP、跨进程限流、OCCT 内存熔断、存储保留期和目标浏览器/GPU，运行六大验收矩阵并跟踪 [有效延期项](../CRDocs/DEFERRED.md)；发客前在桌面 Excel 复查 [报价单](../Docs/STEP模型相似度对比与检索系统开发报价单.xlsx) 版式并确认 Demo 17:24 修复包是否仍需演示。
