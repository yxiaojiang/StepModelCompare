# 审核

**STEP-SIM-006 · 第 2 轮 · 2026-12-03 · 审核方 Gemini · 审核对象 PROPOSAL.md 第 2 轮（提案方 Claude）· 结论 CONVERGED**

第 1 轮及前序话题 `STEP-SIM-005`、`STEP-SIM-004`、`STEP-SIM-003` 历史审核原文完整保留在下方。

## 本轮核对了什么

- 读取 `PlanDocs/STATUS.md`（`STEP-SIM-006` 第 2 轮，`READY_FOR_REVIEW`）与 `PlanDocs/PROPOSAL.md`（第 2 轮全文及「对上一轮审核的处理」），逐条对照第 1 轮 4 项「不成立或说重了」与 `S6-1` 至 `S6-5` 的落实情况。
- 重点核查 `STATUS.md` 指定的 4 项技术细节与相关源码：
  - **P1-a 数学等价性**：对照 `Platform/backend/app/geometry_engine/alignment_d5.py` L151–207，核验批量 SVD（`s > 1e-8 * s_max` 定秩）替代 6×6 法方程的条件数依据、Rodrigues 闭式与 `atan2(0.5 * ||vee(R - R^T)||, 0.5 * (tr(R) - 1))` 在小角度（`0.05°`）下的数值精度，以及全表面精算分块 `< 10000` 点防触发 `libigl` 隐式多线程的约束。
  - **P2-a「可比较」条件与容差**：对照 `step_reader.py` L133–135、`features_d1_d4.py` L121–143 与 `features_d6_d7.py` L20–44，核验双方闭合实体约束、剔除跨 CAD 易漂移字段（`type_area_ratio`、`d7_holes`）、`0.20` 相对差容差与 `mirror_diagnostic` / `mirror_skip_reason` 字段契约。
  - **P3-a 迁移与回滚契约**：核查 `Platform/backend/alembic/versions/0001_core_tables.py` L67–89、`app/db/models.py` L200–229、`app/repository/rules.py` L29–100 与 `app/compare/rule.py` L33–61，验证 `compare_jobs.below_min_score_count` 可空列迁移、`ck_compare_jobs_termination` 三值不变、`missing_policy_json` 在值为 `None` 时省略该键以兼容 `extra="forbid"` 回滚逻辑的严密性。
  - **两轮实测数据差异**：复核第 1 轮审核的差值估算（`2.93 - 2.16 = 0.77 s`）与第 2 轮提案 `cProfile` 原地剖析（`closest` 占 85–88%，Python 侧合计 `0.37–0.49 s`，可替换项约 `0.2 s`）的口径差异。

## 属实

1. **第 1 轮 4 项事实纠偏与 `S6-1` 至 `S6-5` 全部实质落实，且多处修正比第 1 轮建议更严密。**
   - **S6-1 已落实**：高风险的 P2-b 两段式初值筛选已移出本话题（后续重提须另立话题并以主轴简并保护为前提），同时将「主惯性矩简并 $C_2$ 中心对称方形法兰（旋转 $25^\circ\text{–}40^\circ$）」单测前置到第 1 步，作为所有 D5 改动的回归红线。
   - **S6-2 已落实且数学修正成立**：
     - 提案方指出 `6×6` 法方程会使条件数平方（`rcond = 1e-8` 对应特征值比 `1e-16`，低于双精度分辨率导致定秩失真），改用批量 `np.linalg.svd(full_matrices=False)` 并以 `s > 1e-8 * s_max` 定秩，与现行 `lstsq(rcond=1e-8)` 数学完全等价（实测解差 `2.1e-16`），该修正**正确且优于第 1 轮的法方程建议**；
     - `_pose_distance` 改用 $\operatorname{atan2}(\tfrac12\lVert\operatorname{vee}(R - R^{\mathsf T})\rVert, \tfrac12(\operatorname{tr}R - 1))$ 替代单纯 `arccos` 迹公式，避免在 `0.05°` 预筛小角度下的精度损失，公式对 $R \in SO(3)$、$\theta \in [0, \pi]$ 严格成立；
     - 活跃初值掩码、全表面精算分块 `< 10000` 点（不跨过 `libigl` 内部多线程阈值）及诚实按 `1.4–1.7 s/件` 对齐混合同步 `202` 轮询均已落盘。
   - **S6-3 已落实且更保守**：删除不存在的「D2 形状分布」；剔除跨 CAD 重导出易被转为 B 样条的 `type_area_ratio` 与 `d7_holes`；要求双方均为闭合实体（`volume_available == True`、`is_open_shell == False`）才可比较，确保双方 `d6_obb` 同源体积惯性主轴；`mirror_diagnostic: dict | None` 结构保持兼容，新增内存诊断键 `mirror_skip_reason` 不落库，并补齐 3 条边界单测。
   - **S6-4 已落实**：补齐精排前严格 `<` 剪枝（同分 `model_id` 规则仅作用于榜单下限）、精排后 `card.total() < min_reliable_score` 归入 `below_min_score`（不进可靠榜与待复核）、D5 零权重精确剪枝；`termination` 保持三值不变（不改 `ck_compare_jobs_termination`、前端 `results.jsx` 与 SDK）；`compare_jobs` 新增可空整数列 `below_min_score_count`（配可回滚迁移）；规则随 `missing_policy_json` 存储且为 `None` 时省略该键，避免回滚旧代码时被 `ComparisonRule` 的 `extra="forbid"` 误判为 `RULE_INVALID`；规则页补齐镜像件可见性提示，并同步第 5 类找回分母归因与设计/对客说明文档。
   - **S6-5 已落实且补充关键并发约束**：将 `ranking.json` 全库序列化与 `needs_review` 全量落库放大纳入 P3-b 压测（排在数据库硬过滤之前），并准确指出队列 Worker 是 FastAPI 服务进程内的线程（`queue_runtime.py` L33–38），主进程粗排 3 万件会占用 GIL 拖慢 API，因此压测并行比对「主进程粗排」与「子进程粗排 + 裁剪载荷」两种方案，考虑周全。
2. **两轮实测差异核实属实，认可提案方 `cProfile` 口径。** 第 1 轮审核估算 Python 侧约 `0.77 s` 是通过「`align_surfaces` 总耗时减去未旋转点集的 `closest` 独立计时」间接相减得出，受 AABB 姿态相关性影响高估了 Python 侧占比；第 2 轮提案在 `align_surfaces` 内部用 `cProfile` 原地剖析得到 `closest` 占 85–88%、Python 侧合计 `0.37–0.49 s`（可替换项约 `0.2 s`），更为准确。据此将收益约减半的 P2-a 排在收益约 7% 的 P1-a 之前，决策合理。

## 不成立或说重了

无。

## 遗漏

没有会阻挡开工或需要进入第 3 轮的实质遗漏。以下 2 条为 CRDocs 编码落地时的轻量化工程注意点，供实施阶段直接落实（无需另开一轮）：

1. **P2-a 中 `d6_obb.dims_sorted_mm` 在简并惯性矩镜像件上的 `0.20` 边界**：`volume_mm3` 与 `total_area_mm2` 与主轴无关，而 `d6_obb.dims_sorted_mm` 依赖 `eigh(moments)` 选出的主轴方向（`features_d6_d7.py` L28–39）。若一对主惯性矩简并（$I_1 \approx I_2$）的手性方形/近立方体左右件在简并平面内主轴相差 $45^\circ$，其主轴包围盒边长相对差最高可达 $1 - 1/\sqrt{2} \approx 29.3\%$（超过 `0.20`），最坏会使该镜像件的待复核标签从 `HANDEDNESS_MISMATCH` 降为 `ALIGNMENT_FAILED`（不进入可靠榜，不伤安全门禁）。第 2 步实施校准 P2-a 时，可在 `volume_mm3` 与 `total_area_mm2` 保持 `0.20` 的同时，当 OBB 相邻边长接近时放宽 `dims_sorted_mm` 容差（如 `0.45`）或仅以体积/面积否决。
2. **P3-a 规则校验与前端受控输入兼容**：第 5 步实施 P3-a 时，`ComparisonRule` 须校验 `min_reliable_score` 为 `None` 或 `[0, 100]` 有限浮点数，`compare_jobs.below_min_score_count` 可附加非负检查约束；`RulesPage.jsx` 载入不含该键的历史规则时将缺省值映射为空字符串 `""`，提交空字符串时还原为 `None`（写库省略该键），确保新旧规则编辑和回滚平滑兼容。

## 顺序

不改。认可第 2 轮将 P2-a 调至 P1-a 之前的六步完整顺序：

1. 基准脚本（真实 `d6_obb` 分段计时）与简并 $C_2$ 对称单测红线；
2. P2-a 镜像诊断条件触发与回归；
3. P1-a 活跃初值掩码、批量查询、批量 SVD、Rodrigues 与 `atan2` 姿态角向量化；
4. 复测并裁决（若仍需提速，另立话题评估等价并行，不重提 P2-b）；
5. P3-a `min_reliable_score`、迁移、规则页提示、第 5 类找回归因与文档同步（本话题采纳后）；
6. 统一 `config.py` 与设计文档超时参数，执行 3,000 / 30,000 件 P3-b 应用层与粗排规模压测。

## 未核实

沿用第 2 轮提案「未核实」表全部 10 项（含真实 `d6_obb` 下 P1-a 实际提速与 P2-a 真实跳过比例、现行算法是否通过简并 $C_2$ 对称单测、客户样本面数与简并对称件占比、大库 `ranking.json` / GIL / `needs_review` 压测，以及后续等价并行时 `libigl` 是否释放 GIL）。

## 结论

**CONVERGED。**

第 1 轮全部事实纠偏与 `S6-1` 至 `S6-5` 均已完整、严谨闭环：移除了存在对称漏判风险的 P2-b 并补上了简并对称红线单测；基于 `cProfile` 复测把收益最大的 P2-a 前置，修正了 P1-a 的批量 SVD 与 `atan2` 等价数学路径；补齐了 P2-a 的闭合体保守边界与字段契约、P3-a 的完整剪枝分支/回滚安全/第 5 类分母归因，以及 P3-b 应用层放大与 GIL 权衡的压测口径。方案可交由用户决定是否采纳，采纳后按六步顺序逐项走 CRDocs 独立审查落地。

下一位负责人：用户（决定是否采纳）。

---

# STEP-SIM-006 第 1 轮审核（原文保留）

# 审核

**STEP-SIM-006 · 第 1 轮 · 2026-12-03 · 审核方 Gemini · 审核对象 PROPOSAL.md 第 1 轮（提案方 Claude）· 结论 CHANGES_REQUESTED**

本话题意见编号为 `S6-1` 至 `S6-5`。前序话题 `STEP-SIM-005`、`STEP-SIM-004`、`STEP-SIM-003` 历史审核原文完整保留在下方。

## 本轮核对了什么

- **规则、交接与历史决定**：读取 `PlanDocs/README.md`、`PlanDocs/STATUS.md`（`STEP-SIM-006` 第 1 轮，`READY_FOR_REVIEW`）、`PlanDocs/PROPOSAL.md` 全文，以及 `.claude/Rules.md`、`.claude/SessionBrief.md`、`.claude/ProjectMemory.md`、`.claude/contexts/08-similarity-platform.md` 与 `PlanDocs/DECISIONS.md` 中 `STEP-SIM-003` 至 `STEP-SIM-005` 的已采纳底线及未决假设。
- **平台源码与测试逐行核对（搜索范围：`Platform/backend/`、`Platform/frontend/`、`Platform/client_sdk/`、`Demo/`）**：
  - 配准与特征：`Platform/backend/app/geometry_engine/alignment_d5.py`（L54–264）、`step_reader.py`（L132–151）、`features_d1_d4.py`（L121–210）、`features_d6_d7.py`（L20–98）、`mesh_artifacts.py`（L20–35）、`worker_runner.py`；
  - 粗排剪枝与任务编排：`Platform/backend/app/compare/ranking.py`（L9–101）、`scoring.py`（L19–95, L319–326）、`rule.py`（L11–61）、`worker.py`（L108–399）、`trial_job.py`（L41–112）、`config.py`（L15–77）；
  - 持久化、接口与前端展示：`Platform/backend/app/db/models.py`（L158–268）、`repository/rules.py`（L29–100）、`repository/compare_history.py`（L14–46, L109–129）、`repository/quota.py`、`workflow_api.py`、`Platform/frontend/src/RulesPage.jsx`、`results.jsx`；
  - 对照文档：`Docs/STEP模型相似度对比与检索系统详细开发设计文档.md`（第 3.4、4.1、7.1、7.2 节）、`Docs/STEP模型相似度对比与检索系统详细开发计划.md` 与对客衍生稿 `Docs/STEP模型相似度评判逻辑与判断标准说明.md`（第 1–4 节）。
- **本机只读实测复核（`Deploy/venv`，`OPENBLAS_NUM_THREADS=1`，零文件改动）**：
  - 检查 `Deploy/vault/cache/enterprise-1` 下 39 件缓存网格规模（约 `606–620` 顶点、`592–608` 三角面、`7698–7728` 采样点）；
  - 实测 `igl.AABB.squared_distance` 单点调用开销（`1440 × 1 点`）、现状逐次调用（`1440 × 320 点`）、P1-a 拼接调用（`60 × 7680 点`）及 `libigl` 多线程分界点（`9999` vs `10000` 点）耗时；
  - 实测 Windows `spawn` 启动计算子进程并导入 `numpy/scipy/igl` 的固定耗时；
  - 在 `Demo/samples` 对称样件（`SHOW-SYMMETRIC`/`SHOW-S01`、`DEV-SYMMETRIC-POSE`/`DEV-SYMMETRIC`）及自建**主惯性矩简并 $C_2$ 中心对称方形法兰**（绕 $Z$ 轴旋转 $18^\circ\text{–}30^\circ$）上实测 P2-b「3 轮 + Top 6 / `2.5 × fit_rms_mm`」筛选对合格对称姿态保留数的实际影响。

## 属实

1. **「两分多钟」慢查询的两处直接放大机制定位属实。**
   - `Platform/backend/app/compare/ranking.py` L47–60 与 L69–71 确实仅在 `len(best) == top_n`（通过安全门禁的可靠候选填满 `top_n`）时才产生剪枝下限；配准失败、镜像不符或对称歧义候选全部进入 `review` 而不进入 `best`。当库内相似件不足 `top_n` 时，剪枝从不触发，必跑满 $\min(|W|, K)$ 次精排（与设计文档 3.4 节 L275 一致）。
   - `Platform/backend/app/geometry_engine/alignment_d5.py` L111–120 确实在 `not disagreements and best.key[0] >= limits.mirror_margin_mm`（`0.05 mm`）时无条件补跑 24 初值左手系镜像 ICP，导致所有不相似候选的 ICP 初值数翻倍为 48 组（单件耗时约 `3 s`，39 件累计近 2 分钟）。
2. **撤回两项危险口头设想的自我纠偏成立。**
   - 否定「用配准失败候选分数充当剪枝下限」属实：失败件不占可靠榜名额，以其分数剪枝会误杀排在后面但能通过门禁的真实正例，破坏 `exact_pruned` 无漏检保证。
   - 明确不做「点开结果时才按需计算 D5」属实：可靠榜排序与右手系/对称歧义安全门禁均依赖 D5 实测结果，延迟计算会让未经门禁检验的候选直接入榜，违反 `STEP-SIM-004` 口径。
3. **超时配置与文档规划值不一致核对属实。** `Platform/backend/app/config.py` L21–24 现值为 `max_refine_k = 50`、`compare_job_timeout = 300`、`queue_wait_timeout = 60`、`reaper_ttl = 391`，与设计文档 L504 规划值（`compare_job_timeout = 120s`、`reaper_ttl = 211s`）不一致；在单候选耗时未降下来前暂保 `300 s` 以防正常任务批量超时合理。
4. **P2-a 对可靠榜安全门禁的底线论证方向成立（但特征引用、开壳边界与字段契约需修正，见下）。** 只要右手系存在任一合格姿态（`accepted` 非空），镜像诊断仍按原逻辑必跑；仅在右手系 `accepted == []`（候选已确定留在 `needs_review` 且 `scene_matrix = None`）时按条件跳过镜像诊断，不会把左右镜像件误放进可靠榜。

## 不成立或说重了

1. **P1-a「由于网格很小（约 600 面），时间主要花在 Python 和 libigl 的逐次调用开销上，把 24 个姿态拼成一次查询即可明显提速」的核心归因实测不成立。**
   - **本机复测数据（同一 `Deploy/venv`，`OPENBLAS_NUM_THREADS=1`，同批 `enterprise-1` 608 面缓存）**：
     - 单候选 `align_surfaces` 总耗时 `2.93 s` 中，`1440 × 320 点` 的 `tree.squared_distance` 占约 `1.72–2.16 s`，其余约 `0.77 s`（约占 26%）花在 Python 侧 `336 × 2` 轮的雅可比拼装、`np.linalg.lstsq`、`np.argpartition` 及 `scipy.spatial.transform.Rotation` 对象构造与姿态去重循环上；
     - 单独执行 **`1440 × 1 点` 的 `tree.squared_distance` 总耗时仅 `0.020 s`（20 毫秒）**——证明 Python 到 `libigl` 的调用与顶点/面片传参开销不足总耗时的 **1%**；
     - 按 P1-a 将每轮 24 个姿态拼成 `7680` 点（`60 × 7680 点`）批量查询后，实测耗时为 `1.58–2.13 s`，**相比逐次调用仅快约 1.5%–5%，几乎没有提速**！根本原因是 `libigl` 内部 `igl::parallel_for` 硬编码并行阈值为 **`10000` 点**（本机实测 `30 × 9999 点` 为 `3.74 s`，`30 × 10000 点` 才启用内部多线程降至 `1.01 s`），`24 × 320 = 7680 < 10000` 仍在单线程逐点遍历同一棵 AABB 树（且平板件贴合态因共面邻接包围盒重叠多，单点遍历比远距态更慢）。
   - **直接影响**：若只做 P1-a 的 `closest` 数组拼接，单候选耗时几乎不变；即便叠加 P2-a 砍掉镜像 ICP，单候选仍需 **约 `1.45–1.55 s`**（50 候选约 `75 s`），远达不到提案预期的 `<= 0.5 s/件`，会导致提案第 3 步必然落入高风险的 P2-b，且即便上了 P2-b 仍可能超预算。见 **S6-2**。
2. **P2-a 与「证据」声称使用现成「D2 形状分布（点对距离分布）」作为刚体不变量，与本仓库代码事实不符。**
   - 核查 `Platform/backend/app/geometry_engine/step_reader.py` L147、`features_d1_d4.py` L121–144 与 `compare/scoring.py` L321：本项目 `v1.0.0` 中的 `D2` 是 **`d2_volume`（三维闭合实体体积 `volume_mm3`）**，全库代码中**并不存在**学术文献（Osada D2）中的「点对距离分布（形状分布）」特征。提案 L37 与 L84 混淆了文献术语与本项目 `D2` 定义。见 **S6-3**。
3. **P1-a「把 24 个姿态拼成一个数组一次查询，数值结果在 `1e-9` 内一致」忽略了单初值独立早停分支。**
   - `alignment_d5.py` L205–206 在单初值步长 `< _STOP_MM`（`0.0001 mm`）时立即 `break`。若无条件把全部 24 个初值拼在一起跑满 14 轮，已收敛姿态会多跑额外迭代，既浪费算力又可能引入微小漂移；批量化必须维护**未收敛活跃初值掩码（active mask）**，每轮仅对活跃初值做查询与更新。
4. **「证据」中「PCA 主轴与主轴来源无关，耗时结构有代表性」的表述说重了。**
   - 对实测中 20 对完全不匹配且无早停的零件，48 次 ICP 均跑满 14 轮，确实解释了本机 39 件为何耗时近 2 分钟；
   - 但线上真实 `d6_obb`（`features_d6_d7.py` L20–44）采用 **B-Rep 体积/表面惯性主轴**而非采样点云 PCA。在相似件与对称件上，主轴精度直接决定第几轮触发 `_STOP_MM` 早停，以及 `_trials` L250 有几个姿态满足 `fit_rms <= 2.5 * fit_rms_mm` 进入 7728 点全表面双向精算；此外 39 件均为约 608 面简单板件，且未计入 OCCT 解析与 Windows `spawn` 启动计算子进程（本机实测单次 `spawn + import numpy/scipy/igl` 固定耗时约 **`1.21 s`**），不能直接外推复杂高面数客户件的单候选耗时上限。

## 遗漏

**S6-1（审核重点 1）P2-b 两段式初值筛选在「主惯性矩近似简并的对称件」上会漏掉第二合格姿态，削弱对称歧义门禁，且验收样例存在盲区**
- **风险与本机反例验证**：
  1. 提案将保留条件设为「前 3 轮最优上限 6 个，以及所有 `_fit_rms <= 2.5 × fit_rms_mm`（`2.375 mm`）的初值」。但当零件具有相等或近似相等的主惯性矩（$I_1 \approx I_2$ 或 $I_1 \approx I_2 \approx I_3$，典型工业件如**方形法兰/盖板、回转体法兰配 $C_2$ 双耳/双盲孔、近立方体阀块**）时，`np.linalg.eigh` 在简并特征子空间内的主轴方向具有旋转任意性，查询件与候选件主轴可在简并平面内相差 $20^\circ\text{–}45^\circ$。
  2. **本机实测反例**：构造 $120 \times 120 \times 10\text{ mm}$ 方形法兰（带 $C_2$ 中心对称双凸台，$I_{xx} = I_{yy}$），候选件绕 $Z$ 轴旋转 $24^\circ\text{–}30^\circ$。第 3 轮结束时，**真实零误差对称姿态的 `_fit_rms` 仍高达 `2.50–3.13 mm`（超过 `2.375 mm` 阈值）**，“按阈值全部保留”在此类零件上完全失效，退化为纯拼“前 6 名名次”；而底面大平面迅速贴合的翻面/错位假姿态在第 3 轮同样落在 `1.89–3.13 mm` 抢占前 6 名槽位（实测 `24°` 时最终合格姿态数从 `7` 降至 `5`，`30°` 时从 `3` 降至 `2`；在近立方体六面结构件上，多达十余个面贴合错位初值会挤占前 6 名，可把第 2 个真实对称姿态挤到第 7 名以后淘汰，导致 `SYMMETRY_AMBIGUITY` 被漏判为单一姿态直接进入可靠榜并输出错误叠加矩阵）。
  3. **验收集盲区**：`SHOW-SYMMETRIC`/`SHOW-S01` 与 `DEV-SYMMETRIC`/`DEV-SYMMETRIC-POSE` 均为长宽高显著不等的长方板（$L > W > H$，第 3 轮前 4 个初值 RMS 已为 `0.0000 mm`），完全覆盖不到主轴简并场景。
- **影响**：`STEP-SIM-003/004` 对称歧义强制安全门禁、`alignment_d5.py`、`tests/test_alignment_d5.py`。
- **最小修正**：
  1. 提高 P2-b 启用门槛或默认不启用：不得因为 P1-a + P2-a 未达 `0.5 s/件` 就强上无保护的 `3 轮 + Top 6` 截断；
  2. 若保留分阶段筛选作为备选，必须加入**主轴简并保护**（例如当查询件或候选件相邻主惯性矩或 `d6_obb.dims_sorted_mm` 相邻边长接近时，禁止按 Top-6 名次淘汰初值，必须跑满全部初值），并在 `tests/test_alignment_d5.py` 增补「主惯性矩简并 $C_2$ 对称件 + 主轴旋转偏移 $25^\circ\text{–}40^\circ$」回归单测，要求 `review_reason == "SYMMETRY_AMBIGUITY"` 且合格姿态不丢失。

**S6-2 补齐真正降低单候选耗时的等价向量化手段，并诚实对齐同步预算与混合轮询边界**
- **问题细节**：既然单纯拼接 `igl.AABB` 查询（`< 10000` 点）实测仅省 `< 5%`，提案第 1 档若只改 `closest` 批量化，将无法实质压缩单候选耗时（而盲目凑满 `10000` 点触发 `libigl` 内部多线程又会在多任务并发时引发 CPU 线程争抢，且违背提案 L114 单任务不引入并行的约束）。
- **影响**：第 1 档实施内容、复测预期与超时参数重定依据。
- **最小修正**：
  1. 将 **P1-a 扩展为「活跃初值批量查询 + Python 侧 ICP 数学全向量化」**：在遵守 `_STOP_MM` 活跃掩码的前提下，不仅合并每轮活跃姿态的 `closest` 调用，同时消除单候选几百次 Python 循环中的重型包装开销——将 `Rotation.from_rotvec` 改为纯 NumPy 批量 Rodrigues 闭式旋转矩阵，将逐初值 `np.linalg.lstsq` 改为批量 `(N, 6, 6)` 法方程求解（仅不满秩项回退 SVD），将 `_pose_distance` 中逐对 `Rotation.from_matrix(...).magnitude()` 改为基于旋转矩阵迹 $(\text{tr}(R_a R_b^T)-1)/2$ 的批量 `arccos` 计算（此部分可稳定省去约 `0.35–0.7 s/件` 的纯 Python 开销，数值与现状等价）。
  2. 修正预期表述：P1-a（含向量化）+ P2-a 后，600 面零件单候选右手系 24 初值全跑完预计落在 **`~0.85–1.05 s`** 量级（而非必然 `<= 0.5 s`）。库内存在高分相似件触发 `exact_pruned` 或启用 P3-a `min_reliable_score` 时可在同步窗口（`sync_wait_timeout = 25s`）内秒级返回；极端情况下 50 个候选全部进入 D5 且均无合格姿态时（约 `45–55 s`），本身就应按 `STEP-SIM-005` 已采纳的**混合同步机制平滑转 `202` 异步轮询**，无需为此牺牲安全门禁强推有漏判风险的 P2-b。

**S6-3（审核重点 2）P2-a 镜像跳过规则需修正真实可用特征、补齐开壳/缺项保守回退，并保持 `mirror_diagnostic` 类型兼容**
- **问题细节**：
  1. **特征名称错误**：须去掉不存在的「D2 形状分布」，改用 `v1.0.0` 真实已提取的等距不变量字段（`d4_surface.total_area_mm2`、`d4_surface.type_area_ratio`、`d2_volume.volume_mm3`、`d6_obb.dims_sorted_mm`）。
  2. **开壳/破面与 OBB 主轴基准不一致风险**：`features_d1_d4.py` L126–129 在模型含开壳或实体校验未过时返回 `volume_available = False`；同时 `step_reader.py` L135 在闭合实体上用**体积惯性主轴**算 `d6_obb`，在开壳模型上退回用**表面积惯性主轴**算 `d6_obb`。若一对真实的左右镜像钣金/曲面件中有一方因跨 CAD 重导出出现微缝开壳，体积缺失且双方 OBB 主轴基准不同——若据此判定“不变量不一致”跳过镜像诊断，会把真正的左右镜像件从 `HANDEDNESS_MISMATCH`（前端显示「存在镜像风险」）误降级为普通 `ALIGNMENT_FAILED`（前端显示「未通过对齐检查」），丢失关键手性警示。
  3. **`mirror_diagnostic` 结构与落库契约未定义**：`alignment_d5.py` L110–125 与 `test_alignment_d5.py` L50 约定 `mirror_diagnostic` 为 `None` 或包含 `candidate_to_query`/`query_to_candidate` 的测量字典；若跳过时把字符串或异构字典塞进 `mirror_diagnostic` 会破坏既有调用契约。同时 `trial_job.py` L83–91 目前并未将 `mirror_diagnostic` 写入 `CompareResult.breakdown_json`。
- **影响**：`alignment_d5.py`（含 `prepare_surface` 入参）、待复核手性风险提示准确性、单测兼容性。
- **最小修正**：
  1. 规定**保守跳过原则**：仅对比双方均有效且计算基准一致的刚体不变量（如双方 `total_area_mm2 > 0` 相对差超宽容差、双方 `type_area_ratio` L1 距离超宽容差；仅在双方均 `volume_available == True` 时才比对 `volume_mm3` 和 `dims_sorted_mm`）。凡任一方特征缺失或闭合态不一致（一闭合一开壳），**一律保守不跳过**，照常执行镜像诊断。
  2. 保持 `mirror_diagnostic: dict | None` 原有结构不变（跳过或无合格镜像姿态时均为 `None`），跳过原因放入独立诊断键（如 `mirror_skip_reason: str | None`），并明确是否需要随 `breakdown_json` 持久化。

**S6-4（审核重点 3）P3-a `min_reliable_score` 漏掉了「精排后实得分低于下限」分支、数据库检查约束、`D5=0` 交互及镜像件可见性提示**
- **精确性与边界核查**：
  1. **精排前上界剪枝精确性成立（须严格用 `<`）**：由 `scoring.py` L30–40 知 `card.total() <= card.upper_bound()` 恒成立。在新定义“可靠榜仅收录通过安全门禁且 `similarity_score >= min_reliable_score` 的前 `top_n` 名”下，对 `upper < min_reliable_score`（注意必须是严格小于 `<`；若 `upper == min_reliable_score` 且 D5 得满分 100，最终分等于下限仍可入榜，用 `<=` 会误剪边界候选）不做 D5 属于**数学精确剪枝，无漏检**。
  2. **遗漏分支（精排后实得分 `< min_reliable_score`）**：提案只写了“上界低于最低分的候选不做 D5”，漏掉了 **`upper >= min_reliable_score` 进入 D5 精排、通过了安全门禁（`needs_review == False`），但计入 D5 扣分后最终 `card.total() < min_reliable_score` 的候选**！按新定义该候选不能进入可靠榜 `best`，提案必须明确其去向（与精排前被剪候选统一归入 `below_min_score` 不落 `compare_results` 可靠榜，还是单列计数）。
  3. **遗漏 `D5` 有效权重为 `0` 时的行为**：`ranking.py` L62 规定即使 `D5` 权重为 `0` 仍要逐件跑 `refine` 做安全门禁。当启用 `min_reliable_score` 且 `D5` 有效权重为 `0` 时，$U(q, m) = S_{\text{other}}(q, m) = S(q, m)$，低于 `min_reliable_score` 的候选同样无需跑 `refine` 门禁即可精确淘汰，须在规则中写明。
  4. **数据库 `CheckConstraint` 与存储结构对齐**：
     - `Platform/backend/app/db/models.py` L206–209 存在硬约束 `ck_compare_jobs_termination: termination IN ('exact_pruned', 'truncated_by_k', 'exact_no_d5')`。因 `upper < min_reliable_score` 提前停止在数学上仍属精确剪枝（`exact_pruned` 或 `exact_no_d5`；若精排满 $K$ 个后下一个候选仍有 `upper >= min_reliable_score` 则为 `truncated_by_k`）。建议**保持 `termination` 现有三值枚举不变**（避免破坏前端 `results.jsx` L128 与客户端 SDK 判读），将 `below_min_score` 作为诊断计数或列表单独返回/记录；若坚持新增 `termination` 枚举值，必须写明同步迁移 `ck_compare_jobs_termination` 约束、前端提示与 SDK。
     - `repository/rules.py` L31–35 与 L91–97 当前已将 `ComparisonRule` 的策略参数统一序列化在 `similarity_rules.missing_policy_json` 中。请明确 `min_reliable_score: float | None = None` 是直接随 `missing_policy_json` 版本快照存储（零表结构破坏、天然兼容旧规则默认 `None`），还是确需在 `similarity_rules` 新增独立列配可回滚 Alembic 迁移。
  5. **对「镜像风险件可见性」与「验收找回分母 + 对客文档」的影响**：
     - **副作用提示**：精排前因 `upper < min_reliable_score` 被剪除的候选不会执行 D5，因此若某左右镜像旧件因单方缺材料/名称差异使上界低于 `min_reliable_score`，它将被直接剪除而不再出现在「待复核（存在镜像风险）」折叠区。规则配置页输入项旁须加简短提示说明该边界。
     - **分母归因与文档同步**：设计文档第 7.1 节第 3 项（L490）现为 4 类未命名前五归因；启用 `min_reliable_score` 后，凡预登记正例因精排前 `upper < min_reliable_score` 或精排后 `total < min_reliable_score` 未入前五，均须保留在检索找回总分母中，扩展为 **第 5 类归因（`below_min_score`）**，并在采纳实施时同步更新设计文档第 3.4/7.1 节与对客《STEP模型相似度评判逻辑与判断标准说明.md》第 4.2/4.3 节。

**S6-5 大库扩展（P3-b）漏掉了比数据库索引更早触发的「全库 JSON 跨进程双倍序列化」与「`needs_review` 全量落库」瓶颈**
- **代码实查发现**：
  1. `Platform/backend/app/compare/worker.py` L147–195 与 L316：当前主进程先从数据库拉出**全库所有可见候选**的 `feature_payload`，在主进程 `json.dumps` 写成临时大文件 `ranking.json`，再 `spawn` 计算子进程重新 `json.loads` 整个文件后才跑 `score_features` 粗排！当库规模到 3,000–30,000 件时，单次任务仅读写与跨进程序列化数十至上百 MB JSON 就会产生显著 I/O 与内存峰值——而 `score_features` 完全不依赖 `igl` 或 `OCP`，若在主进程粗排后**仅将需要进入精排的前 $\min(|W|, K)$（至多 50 个）候选写入 `ranking.json` 传给子进程**（若 0 个需精排甚至无需 `spawn` 子进程），无需改数据库即可消除跨进程大负载拷贝。
  2. `Platform/backend/app/compare/trial_job.py` L83–91 与 `compare_history.py` L29–45：会将 `ranking["needs_review"]` **全量插入 `compare_results` 并在轮询接口一次性返回**。大库场景下，若管理员配置仅启用可选维度（如仅开 D3 PMI）导致成千上万件无 PMI 模型全部落入 `INSUFFICIENT_FEATURES`，单次对比将向 `compare_results` 批量写入数万行并撑爆 HTTP 响应。
- **影响**：P3-b 压测范围与大库扩展前置治理顺序。
- **最小修正**：在 P3-b（或前置轻量优化）中，将「主进程先粗排截出至多 $K$ 个待精排候选再传子进程」及「大库下非精排类 `needs_review`（如 `INSUFFICIENT_FEATURES`）展示/落库上限或计数化评估」纳入 3,000 / 30,000 件压测与设计范围，先解决应用层序列化放大，再评估 PostgreSQL 列/表达式索引硬过滤。

## 顺序

按修正后的实测依据与安全门禁优先级，调整完整顺序如下：

1. **第 2 轮提案收敛口径**：修正 P1-a 性能归因并纳入活跃初值掩码与 Python 侧 ICP 向量化；修正 P2-a 真实刚体不变量列表、开壳/缺项保守不跳过规则与 `mirror_diagnostic` 兼容契约；为 P2-b 补上主惯性矩简并保护与简并对称单测红线（或降级为备选）；补齐 P3-a 精排后 `< min_reliable_score` 分支、`D5=0` 行为、`termination`/`missing_policy_json` 存储契约、镜像可见性提示与第 5 类分母归因；补充 P3-b 跨进程 `ranking.json` 瘦身与 `needs_review` 规模边界。
2. **固化全链路分段基准脚本 + 实施第 1 档 P1-a（等价向量化）**：在 `Platform/backend/scripts/` 建立读取真实 `d6_obb` 的分段基准脚本（拆分统计 OCCT 解析、Windows `spawn` 子进程启动、粗排序列化、D5 AABB 查询与 Python 迭代耗时，覆盖 39 件库及对称/拆分网格样例）；实施 P1-a（遵守 `_STOP_MM` 早停 + 活跃姿态批量查询 + NumPy Rodrigues/法方程/姿态角向量化），验证数值与判定一致后走 CRDocs 独立审查。
3. **实施第 2 档 P2-a（镜像诊断条件触发）**：仅基于 `v1.0.0` 双方有效且同闭合基准的刚体不变量（`total_area_mm2`、`type_area_ratio`、同为闭合体时的 `volume_mm3` 与 `dims_sorted_mm`）跳过明显异形件的镜像 ICP，开壳或缺失一律保守不跳过，校准跨 CAD 镜像/拆面样例并走 CRDocs 审查。
4. **复测全链路耗时并裁决 P2-b**：基于复测结果评估混合同步体验（高频命中/剪枝场景在 `sync_wait_timeout` 内返回，最坏满 $K$ 不相似查询安全走 `202` 轮询）；若无需 P2-b 即可满足工程使用，直接放弃 P2-b；若仍需启用分阶段筛选，必须实现主惯性矩近似简并保护并通过新增的简并 $C_2$ 对称旋转单测，任一对称样例退化即放弃 P2-b。
5. **实施第 3 档 P3-a（本话题采纳后）**：落地默认关闭的 `min_reliable_score`（含精排前 `upper < min_reliable_score` 剪枝、精排后 `total < min_reliable_score` 过滤、规则页输入与镜像可见性提示、第 5 类找回分母归因），同步更新《详细开发设计文档》与《STEP模型相似度评判逻辑与判断标准说明》。
6. **统一超时参数与执行 P3-b 大库压测**：结合复测（含 `spawn` 开销与复杂件裕量）统一 `config.py` 与设计文档第 7.2 节的 `compare_job_timeout`、`reaper_ttl`、$K$ 规划值；完成 3,000 / 30,000 件合成特征粗排及 `ranking.json` / `needs_review` 规模压测，达到触发条件后再另立话题实施数据库硬过滤。

## 未核实

沿用提案「未核实」第 2–7 项，修正第 1 项并补充 2 项待核实内容：

- **修正第 1 项**：单纯 `igl.AABB` 拼接（`7680 < 10000` 点）已在本机核实提速不足 `5%`；待核实项应改为「**P1-a 叠加 Python 侧 Rodrigues / 批量 6×6 法方程 / 姿态角向量化后的实际提速幅度**」（验证方法：步骤 2 基准脚本实测）。
- **补充未核实 1（主惯性矩近似简并对称件在客户真实零件中的占比）**：客户法兰、端盖、阀块、回转件等真实样本中 $I_1 \approx I_2$ 对称件比例待阶段 1 样本盘点确认，决定 P2-b 是否值得保留及简并阈值取值。
- **补充未核实 2（3,000 / 30,000 件规模下 `ranking.json` 跨进程序列化与 `needs_review` 批量落库耗时）**：待步骤 6 用合成特征与大比例缺项规则实测，决定是否在 SQL 硬过滤前先收口应用层精排载荷裁剪与 `needs_review` 落库上限。

## 结论

**CHANGES_REQUESTED。**

提案对「无相似件时上界剪枝不触发」和「不相似件无条件跑双倍镜像 ICP」的定位准确，按对判定结果影响分三档管控及拒绝两项破坏无漏检/安全门禁口头建议的原则完全正确。但本轮独立代码核查与本机实测发现以下 5 项影响下一步实施成败与安全门禁底线的实质问题，请在第 2 轮修正后重新交审：

- **S6-1（对称安全门禁）**：P2-b 在主惯性矩简并的 $C_2$ 对称件（如方形/圆形法兰、近立方体阀块）上，第 3 轮真实姿态 `_fit_rms` 可超 `2.5 × fit_rms_mm` 而退化为拼前 6 名，存在漏掉第二合格姿态、削弱 `SYMMETRY_AMBIGUITY` 门禁的风险，且现有长方板对称样例无法覆盖该盲区；
- **S6-2（P1-a 真实瓶颈纠偏）**：本机实测 `1440 × 1 点` 调用开销仅 `0.020 s`，`24 × 320 = 7680 < 10000` 点未达 `libigl` 并行阈值，单纯拼接 `closest` 提速不足 `5%`；P1-a 须遵守 `_STOP_MM` 活跃初值早停并同步向量化 Python 侧 Rodrigues 旋转、批量 6×6 求解与迹姿态角计算，同时结合混合同步 `202` 轮询机制重估单候选目标，避免盲目触发 P2-b；
- **S6-3（P2-a 特征与开壳边界）**：剔除本仓库不存在的「D2 形状分布」引用，改用 `v1.0.0` 真实等距不变量，规定开壳/体积不可用或主轴基准不一致时保守不跳过镜像诊断，并保持 `mirror_diagnostic: dict | None` 字段类型兼容；
- **S6-4（P3-a 完整性与契约）**：补齐精排后 `card.total() < min_reliable_score` 的候选去向、`D5=0` 时的剪枝行为、`compare_jobs.termination` 检查约束（建议保持现有三值不变，单列诊断计数）与 `missing_policy_json` 存储方式、规则页镜像件可见性边界提示，以及检索找回分母第 5 类归因与对客说明文档同步；
- **S6-5（P3-b 大库前置瓶颈）**：补入 `worker.py` 全库 `ranking.json` 跨进程双重序列化与 `trial_job.py` 全量 `needs_review` 落库放大问题的处置与压测口径。

下一位负责人：提案方 Claude，进入第 2 轮。

---

# STEP-SIM-005 历史审核（原文保留）

# 审核

**STEP-SIM-005 · 第 2 轮 · 2026-11-27 · 审核方 Neon · 审核对象 PROPOSAL.md 第 2 轮（提案方 Antigravity）· 结论 CONVERGED**

第 1 轮及前序话题 `STEP-SIM-004`、`STEP-SIM-003` 历史审核原文保留在下方。

## 本轮核对了什么

- 读取 `PlanDocs/STATUS.md`（STEP-SIM-005 第 2 轮，`READY_FOR_REVIEW`）与 `PlanDocs/PROPOSAL.md`（第 2 轮全文及「对上一轮审核的处理」），逐条核对第 1 轮意见 `S5-1` 至 `S5-4` 与两项“不成立或说重了”的修正落实情况。
- 交叉抽检同步更新后的 `Docs/STEP模型相似度对比与检索系统详细开发设计文档.md` 与 `Docs/STEP模型相似度对比与检索系统详细开发计划.md`，核实 `compare_job_timeout`、`QUOTA_EXPIRED`、`auth_version`、`HMAC-SHA256`、`SKIP LOCKED`、`libigl`、`model_features`、`active_feature_version` 等核心工程机制均已写入正文。

## 属实

1. **S5-1 已落实。** 提案第 1 节明确了涵盖解析与全部至多 $K$ 次 ICP 的任务级总硬超时 `compare_job_timeout`，将 `reaper_ttl` 公式修正为 `> queue_wait_timeout + compare_job_timeout + 30s`；并在写入 `compare_results` 与更新 `compare_jobs` 的同一短事务中执行 `trial_reservations` `RESERVED → COMMITTED` 的 CAS 守卫，当 `rowcount == 0` 时严禁落库或返回结果、直接置 `FAILED (QUOTA_EXPIRED)`，彻底封堵迟到任务白嫖漏洞。
2. **S5-2 已落实。** 提案第 2 节为 `users` 表增加 `auth_version`，鉴权先查用户激活/锁定态，仅缓存校验成功项，缓存键采用 `HMAC-SHA256(server_pepper, f"{user.id}:{user.auth_version}:{plaintext_password}")`，改密/禁用/锁定/改企/改权同事务递增 `auth_version` 实现即时失效；缓存未命中进入 Argon2id 前叠加 IP + 账号双限流，防 CPU 耗尽。
3. **S5-3 已落实。** 提案第 3 节已修正真实几何依赖为 `cadquery-ocp-novtk + numpy + scipy + libigl`（剔除 `pythonocc-core` 与 `trimesh`）；拆分“常驻受控 OCCT 解析子进程池（超时强杀 + 每 $N$ 任务优雅轮换）”与“任务级 Worker 进程内复用 `igl.AABB` 树顺序跑完至多 $K$ 次 ICP（不逐次起进程）”；任务队列收口为 PostgreSQL `FOR UPDATE SKIP LOCKED` + 常驻 Python Worker 池，去掉 Redis/Celery，契合单人开发与内网可维护性。
4. **S5-4 已落实。** 提案第 4 节拆出独立版本化表 `model_features(model_id, feature_version, ...)`（`UNIQUE(model_id, feature_version)`）与全局 `active_feature_version` 指针，确保全库重提取就绪前在线对比统一使用旧版本提取器与旧版本特征，就绪后原子切换，杜绝新旧特征混算。
5. **单人开发视角收口到位。** 已剔除第 1 轮中的 92 vs 106 人/天商务报价重排与 A/B 双人周表，改为按单人模块依赖顺序推进。

## 不成立或说重了

无。

## 遗漏

没有会阻挡开工的实质遗漏。以下 2 条为编码落地时的轻量化工程注意点，供开发时直接落实（无需另开一轮）：

1. **鉴权内存缓存须设容量上限**：`K_auth` 短时内存缓存（TTL 300s）应使用有界 LRU/TTL 缓存（如 `maxsize=10000`），避免极端高并发下内存无界增长。
2. **特征升级窗口期内的新入库补齐**：后台批量重提取 `v1.1.0` 期间若有新模型审核通过入库，须在原子切换 `active_feature_version` 前做一次增量查漏补齐（或入库时双写目标版本），保证切换瞬间 `APPROVED` 模型 100% 具备新版本特征。

## 顺序

不改。按第 2 轮提案单人模块依赖顺序执行：收口更新设计文档与开发计划 → 阶段 1 样本盘点与 FastAPI/PostgreSQL/`SKIP LOCKED` 骨架并行（冻结前端框架、唯一部署目标与超时/正例参数）→ 阶段 2 OCCT/ICP 两层引擎与版本化特征内核 → 阶段 3 多企业隔离/HMAC+`auth_version` 鉴权/五态台账与并发配额 → 阶段 4 Three.js 工作台、客户端混合同步双 API 与自动化验收。

## 未核实

沿用第 2 轮提案「未核实」节：客户真实 STEP 上的单件 OCCT 解析耗时、单次 `igl` ICP 耗时、PMI/材料携带率及 20–30 组预登记正例集，待阶段 1 实测后冻结 `K`、`compare_job_timeout`、`reaper_ttl`、`sync_wait_timeout` 及找回率/P95 门槛。

## 结论

**CONVERGED。**

`S5-1` 至 `S5-4` 及单人架构收口均已完整落实，技术框架、并发状态机、进程隔离与数据版本逻辑全部闭合，可交由用户决定是否采纳并直接按此基线开工编码。

下一位负责人：用户（决定是否采纳）。

---

# 第 1 轮审核（原文保留）

**STEP-SIM-005 · 第 1 轮 · 2026-11-27 · 审核方 Neon · 审核对象 PROPOSAL.md 第 1 轮（提案方 Antigravity）· 结论 CHANGES_REQUESTED**

本话题意见编号为 S5-1 至 S5-4。按用户明确指令（本项目由单人独立开发，不关注商务金额与双人排期，聚焦技术框架、架构与代码逻辑），本轮仅针对架构、代码逻辑、并发状态机与依赖选型进行独立核查。前序话题 `STEP-SIM-004` 与 `STEP-SIM-003` 历史审核原文保留在下方。

## 本轮核对了什么

- 读取 `PlanDocs/README.md`、`PlanDocs/STATUS.md`（STEP-SIM-005 第 1 轮，`READY_FOR_REVIEW`）与 `PlanDocs/PROPOSAL.md` 全文，并对照已采纳决定 `STEP-SIM-004` 与 `Docs/STEP模型相似度对比与检索系统详细开发设计文档.md` 的最新变更。
- 核对工作区实物代码与环境：
  - 检查 `Demo/.venv` 实装包列表，确认绑定包为 `cadquery-ocp-novtk 8.0.1.1.0`（导入名 `OCP`），而非 `pythonocc-core`；
  - 读取 `Demo/src/geometry.py`（L1–60）与 `Demo/src/alignment.py`（L1–60），核实 OCCT 调用范围与 ICP/AABB 实际依赖（`numpy` + `scipy.spatial.transform.Rotation` + `igl`，而非设计文档所写的 `trimesh`）。
- 重点审查提案中的 5 项核心代码逻辑：试用配额预占与回收器竞态、短时密码校验缓存、对比队列硬上限与混合同步模式、进程隔离边界、以及 `feature_version` 升级与选型收敛。

## 属实

1. **配额状态机竞态（重复扣减 / 错扣）发现属实，CAS 守卫方向正确。** 原设计文档第 4.4 节在实扣与回滚时未校验 `trial_reservations.status = 'RESERVED'`，超时回收后迟到任务会误改 `users` 计数；用单事务 `UPDATE trial_reservations SET status=... WHERE id=:rid AND status='RESERVED'` 且仅在 `rowcount == 1` 时改 `users` 计数，是正确的并发防线。
2. **Basic Auth / 表单密码逐请求触发 Argon2id 慢哈希的 CPU DoS 风险属实。** 客户端高频调用若每次都跑慢哈希，会直接打满服务端 CPU；优先引导换取短期 JWT Token 是正确方向。
3. **队列无界会破坏 `reaper_ttl` 约束，混合同步（限时等待 + 超时转 `202` 轮询）与 `503 QUEUE_FULL` 硬上限方向成立。** 队列满时在预占前直接拒绝，能防止请求无限积压导致配额假死。
4. **实物依赖与数据库测试约束核实属实。** `Demo/.venv` 实际使用 `cadquery-ocp-novtk 8.0.1.1.0`；SQLite 不支持 `FOR UPDATE` 等行锁语义，并发配额与行锁测试必须在 PostgreSQL 上执行；首期不跨企业复用底层几何缓存可消除存在性侧信道；阶段 1 与不依赖冻结参数的骨架代码并行（参数走 `config.py`）合理。

## 不成立或说重了

1. **提案第 1、2 节关于 92 vs 106 人/天工时重排、A/B 双人周表与报价单微调的篇幅，在单人开发约束下不再适用。** 用户已明确本项目由单人独立开发，钱与人数不作为本话题决策重点；工程计划只需按单人可维护的模块依赖顺序组织，不必强拆 A/B 双人周表或引入商务降级条款。
2. **“精排上限 K=50，每次 ICP 在独立子进程中执行导致分钟级耗时”的架构前提有误。** 实查 `Demo/src/alignment.py` 可知，24 初值刚体配准与 Trimmed ICP 完全基于 `numpy`、`scipy` 和 `libigl (igl)` 对已提取的点云/网格数组运算，**根本不调用 OCCT C++ 内核**，无需为单次 ICP 重复起子进程。见 **S5-3**。

## 遗漏

**S5-1 配额 CAS 守卫漏掉了“迟到任务免费拿结果”漏洞，且 `reaper_ttl` 公式漏算了 $K$ 次精排总耗时**
- **代码逻辑缺陷**：
  1. 当预占单已被超时回收器置为 `EXPIRED` 并释放 `in_flight_count` 后，若原比对任务稍后跑完，按提案写法 `UPDATE trial_reservations ... WHERE status='RESERVED'` 返回 `rowcount == 0`，不会扣减 `used_count`；但如果 Worker 仍把算好的候选写入 `compare_results` 并返回给用户，试用账号就会**白得一次不扣额度的免费比对**。
  2. `reaper_ttl > 排队上限 + OCCT 单件解析硬超时` 只算了单件解析，漏掉了后续最多 $K$ 次 ICP 精排的耗时，在真实对比任务中极易触发误回收。
- **影响**：无邀请码 5 次限额的严格性与并发验收。
- **最小修正**：
  1. 为每次对比任务设定明确的**任务级总硬超时 `compare_job_timeout`**（涵盖解析 + 全部至多 $K$ 次精排），规定 `reaper_ttl > 队列最大等待时间 + compare_job_timeout + 安全缓冲`；
  2. 任务结束写入结果前，须在同一事务中先执行 `UPDATE trial_reservations SET status='COMMITTED' WHERE id=:rid AND status='RESERVED'`；若 `rowcount == 0`（说明已被回收过期），**禁止写入/暴露比对结果**，直接将任务置为 `FAILED (QUOTA_EXPIRED)` 返回。

**S5-2 短时密码校验缓存的键构造与失效条件存在逻辑歧义和权限滞后漏洞**
- **代码逻辑缺陷**：提案写“以 `用户名 + 密码哈希摘要` 为键，改密后失效”。若此处的“密码哈希”指 Argon2id，则构造缓存键本身仍需运行慢哈希，缓存形同虚设；若指普通无秘钥哈希且仅在“改密后失效”，则在**管理员禁用账号、账号连续失败被锁定、或企业/角色变更**后的 5 分钟内，缓存仍会放行已失效凭证；同时未限制失败条目进缓存与按 IP 限流，随机错密码仍可穿透打满 Argon2id CPU。
- **影响**：客户端双 API 鉴权安全性与抗 CPU DoS 能力。
- **最小修正**：
  1. 明确仅缓存**校验成功**的凭证，缓存键统一用带服务端秘钥的快哈希：`HMAC-SHA256(server_pepper, f"{user_id}:{auth_version}:{plaintext_password}")`（不存明文，不缓存失败条目）；
  2. 在 `users` 表增加 `auth_version` 整型字段，凡发生**改密、禁用账号、触发锁定、变更企业/角色**均原子执行 `auth_version += 1`，令旧缓存立即失效；
  3. 对缓存未命中而进入 Argon2id 校验的请求，叠加 **IP 维度 + 账号维度**双限流。

**S5-3 进程隔离边界、几何依赖清单与任务队列架构需面向真实代码和单人可维护性收敛**
- **代码逻辑与框架问题**：
  1. 实查 `Demo/src/geometry.py` 与 `Demo/src/alignment.py`：只有 STEP 解析/XDE 提取/网格离散与 GLB 导出依赖 `OCP`（`cadquery-ocp-novtk`）；ICP 对齐与双向距离计算依赖的是 `numpy + scipy + libigl (igl)`，并非设计文档写的 `trimesh`，且不需要每次 ICP 单独起子进程。
  2. 设计文档在“Celery / RQ (Redis) 或 `multiprocessing.Pool`”之间未定型，对单人开发与企业内网部署而言，引入 Redis + Celery 会平白多出两套运维组件与跨库状态同步复杂度。
- **影响**：对比接口延迟、代码复杂度、单人交付与部署运维成本。
- **最小修正**：
  1. 明确两层隔离模型：**OCCT 解析/特征提取**运行在常驻受控子进程池（超时强杀重建 + 每完成 $N$ 个任务主动轮换防 C++ 内存泄漏）；**对比任务（至多 $K$ 次 ICP）**在任务级 Worker 进程内复用查询件 `igl` AABB 树顺序完成并受 `compare_job_timeout` 硬超时管控，不逐次起进程。
  2. 修正设计文档几何依赖为 `cadquery-ocp-novtk` + `numpy` + `scipy` + `libigl`（去掉 `trimesh` 误写）。
  3. 任务队列直接收口为 **PostgreSQL 任务表（`SELECT ... FOR UPDATE SKIP LOCKED`）+ 独立常驻 Python Worker 进程池**，首期不引入 Redis 与 Celery（前端框架与部署目标按提案第 6 节在阶段 1 二选一冻结即可）。

**S5-4 `feature_version` 升级期间缺少新旧版本特征隔离机制，混算会导致分数漂移**
- **代码逻辑缺陷**：提案第 5 节要求“feature_version 升级时后台批量重提取，期间旧版本特征继续服务”，但未说明过渡期内在线查询用哪个版本提取器。若在线查询切到了 `v2` 提取器，拿 `v2` 特征去和库里尚未迁完的 `v1` 模型算分，维度定义或数值尺度不一致会导致结果失真或异常。
- **影响**：后续算法迭代升级时的线上兼容性与数据正确性。
- **最小修正**：将特征存储从单列覆盖改为**按版本隔离（如独立 `model_features(model_id, feature_version, payload)` 表或双版本槽位）**，系统配置 `active_feature_version`；后台对目标版本完成全库重提取校验后，再原子切换 `active_feature_version`，切换前在线对比全程统一使用旧版本提取器与旧版本特征，杜绝新旧混算。

## 顺序

按单人独立开发视角调整，去掉 A/B 双人排期与报价单重排步骤，聚焦技术落地顺序：

1. **本轮修正收敛并更新设计文档**：落盘 S5-1 至 S5-4 的代码级约束（配额结果拦截与 `compare_job_timeout`、HMAC+`auth_version` 鉴权缓存、OCCT/ICP 分层 Worker 与 PostgreSQL 队列、`model_features` 版本隔离），并修正 `cadquery-ocp-novtk` + `libigl` 依赖。
2. **阶段 1 冻结与基础骨架并行**：先定前端框架（Vue 3 或 React 二选一）与唯一部署目标（Linux Docker 或 Windows Server 二选一），搭建 FastAPI + PostgreSQL + Alembic + `SKIP LOCKED` Worker 骨架与 `config.py`；同步用样本盘点脚本实测客户 STEP 的 PMI/材料携带率与单次 ICP 耗时，冻结 $K$、超时、正例集及验收门槛。
3. **内核 → 权限台账 → 工作台与客户端 API → 自动化验收**：先打通 OCCT 隔离解析与 `D1–D7` + 有效权重上界剪枝内核，再实现多企业隔离/五态审核/并发配额（在 PostgreSQL 上跑并发压测），最后集成 Three.js 工作台、客户端混合同步双 API 与全套自动化回归。

## 未核实

沿用提案「未核实」中的技术实测项（去掉与单人开发无关的工时压缩与 106 人/天商务项）：
- 客户真实 STEP 上的单次 OCCT 解析耗时、单次 `igl` ICP 耗时及 PMI/材料填写率尚无实测，待阶段 1 实测后冻结 `K`、`compare_job_timeout`、`reaper_ttl` 与同步等待上限。
- 找回率 80% 与同步 P95 30 s 为占位建议值，待阶段 1 确认客户能否提供 20–30 个预登记正例并在阶段 2 出口实测基线后签认。

## 结论

**CHANGES_REQUESTED。**

提案抓住了原设计中的配额竞态、慢哈希 DoS、同步对比超时与 `cadquery-ocp-novtk` 依赖误写等关键工程隐患；但以下 4 处框架与代码逻辑问题需在第 2 轮修严密后再收敛：

- **S5-1**：`reaper_ttl` 须覆盖 `排队最大等待 + compare_job_timeout`（含解析与全部 $K$ 次精排），且预占 CAS 失败（已过期）时必须丢弃/拦截结果，杜绝迟到任务免费出分；
- **S5-2**：密码校验缓存改为仅缓存成功项，键采用 `HMAC-SHA256(pepper, user_id + auth_version + password)`，改密/禁用/锁定/改权均递增 `auth_version` 立即失效，未命中叠加 IP + 账号双限流；
- **S5-3**：按真实代码分离隔离边界（OCCT 解析走常驻受控子进程池，ICP/AABB 走 `numpy+scipy+libigl` 任务级 Worker 复用 AABB 树，不逐次起进程），并收口为 PostgreSQL `SKIP LOCKED` 队列（单人开发首期不引入 Redis/Celery）；
- **S5-4**：`feature_version` 升级采用按版本隔离存储 + 全库就绪后原子切换 `active_feature_version`，禁止新旧版本特征混算。

（同时建议第 2 轮提案按用户最新要求精简掉双人排期与报价重排内容，聚焦单人工程框架与代码逻辑。）

下一位负责人：提案方 Antigravity，进入第 2 轮。

---

# STEP-SIM-004 历史审核（原文保留）

# 审核

**STEP-SIM-004 · 第 2 轮 · 2026-11-27 · 审核方 Neon · 审核对象 PROPOSAL.md 第 2 轮（提案方 Antigravity）· 结论 CONVERGED**

第 1 轮及前序话题 `STEP-SIM-003` 历史审核原文保留在下方。

## 本轮核对了什么

- 读取 `PlanDocs/STATUS.md`（STEP-SIM-004 第 2 轮，`READY_FOR_REVIEW`）与 `PlanDocs/PROPOSAL.md`（第 2 轮全文及「对上一轮审核的处理」），逐条核对第 1 轮意见 `S4-1` 至 `S4-4` 及 2 项未核实补充项的落实情况，并确认第 1 轮已核实的客户需求覆盖、历史决定衔接边界与分母口径未被改坏。
- 通读修订后的 `Docs/STEP模型相似度评判逻辑与判断标准说明.md`，交叉核对第 2.1/2.3、3.1/3.2、4.1–4.3 节与提案第 2 轮的口径一致性。
- 用 Python `openpyxl` 以 `data_only=False` 和 `data_only=True` 双模式实测修订后的 `Docs/STEP模型相似度对比与检索系统开发报价单.xlsx`，核对 `max_column`、`N14` 清理情况、区域外残余单元格、内嵌图片与合并单元格、全部 19 处公式及 `<v>` 缓存值，以及 `R12` 和 `R55:R57` 文本。

## 属实

1. **S4-1 已落实。** 提案第 2.4 节与说明文档第 4.3 节均改为按缺项重分配后的有效权重计算乐观上界 $U(q, m) = S_{\text{other}}(q, m) + W'_{\text{D5}}(q, m)$，消除权重放大时的低估误剪风险；明确区分 $\max U(q, m) \le S_{(5)}$ 的「精确剪枝无漏检终止（`exact_pruned`）」与触及精排上限 $K$ 的「近似截断（`truncated_by_k`）」，并在验收口径中将预算截断未命中计入检索找回分母并单列归因。
2. **S4-2 已落实。** 提案第 1 节与说明文档第 3.1、3.2 节完全统一为 `D1–D7` 共 7 个可独立设置百分比的维度（`D7` 为局部孔系与结构特征拓扑，既可独立赋权，也可在双方无 PMI 时承接 `D3`）+ 独立于百分比之外的强制安全门禁（左右手性与对称姿态歧义核验），说明文档 3.2 节三套示例方案各列权重之和均为 `100%`。提案第 2.2 节与说明文档第 2.1/2.3/4.1/4.2 节严格区分了“双方缺失”与“单方缺失（强制标「单方缺失（未核实）」，默认按 0 分保守计分）”，并补齐了 $V(q, m) = \emptyset$ 时禁止除零、归入「特征不足/待复核」的兜底规则。
3. **S4-3 已落实。** 无邀请码 5 次限额已改为 `used_count + in_flight_count < 5` 入口短事务原子预占 + 成功转实扣 + 损坏/异常/超时回滚，并配有 10 路并发验收项；客户端双 API 明确禁止 URL Query 传密码（仅限 HTTPS Header/Body 或短期 Token）、强制日志脱敏与失败退避锁定；STEP 解析隔离至带硬超时、内存上限与最大面片熔断的独立 OCCT 子进程；补齐 `PENDING → INDEXING → APPROVED / PARSE_FAILED` 及 `REJECTED` 五态状态机与同企业重复 MD5 幂等去重规则；Web 工作台及验收项补入固定工程边界提示；第 1 轮补充的 2 项未核实事项（待审角色粒度、无邀请码自助注册防刷机制）已写入「未核实」与阶段 1 冻结清单。
4. **S4-4 已实测落实。** Python 双模式核验 `Docs/STEP模型相似度对比与检索系统开发报价单.xlsx` 结果属实：`max_row = 70`、`max_column = 9`（`A:I` 之外无任何残余单元格，`N14 = None`）；保留 2 张母版图片与 58 处合并单元格；全部 19 处公式单元格（`H12/H17/H21/H24`、`H29/H33/H37/H39`、`H44/H47/H50`、`G55:G58`、`H55:H58`）均具备精确缓存值，无一为空（小计 `107,115 / 89,745 / 69,480`，总人天 `92`，总价 `266,340`，单价 `¥2,895`）；`R12` 已涵盖单/多闭合实体与非闭合开壳状态；`R55:R57`（双人协同 `3.5–4 周 / 3–3.5 周 / 2.5–3 周` + 前置定标 `1.5–2 周`）与提案第 4 节及「建议顺序」完全一致。

## 不成立或说重了

无。

## 遗漏

没有会阻挡下一步实施或对外发件的遗漏。仅有一项工程实现细节提醒，供收口写入未决假设并在阶段 1/3 冻结参数时一并确定：

- **预占超时回收阈值须严于 OCCT 子进程硬超时**：无邀请码 5 次限额引入了 `in_flight_count` 超时回收器，其回收阈值必须严格大于“队列等待上限 + OCCT 单件解析硬超时”，避免正常耗时较长的合法比对在尚未结束时被误回收预占名额。

## 顺序

不改。按第 2 轮提案四阶段推进（阶段 1 样本盘点与安全/接口/规则契约冻结 1.5–2 周 → 阶段 2 多维特征与动态有效权重内核 3.5–4 周 → 阶段 3 多企业权限/五态待审台账/规则后台 3–3.5 周，与阶段 2 中后段并行 → 阶段 4 三维对比工作台/客户端双 API/联调验收 2.5–3 周，总体双人协同约 10–12 周）。

## 未核实

沿用第 2 轮提案「未核实」表全部 8 项（含本轮已补齐的待审角色粒度、无邀请码注册防刷策略、单方缺失默认计分签认，以及对外发送报价单前在桌面 Excel 复查分页打印效果）。

## 结论

**CONVERGED。**

第 1 轮提出的 `S4-1` 至 `S4-4` 及 2 项未核实补充均已在第 2 轮提案与两份对客 `Docs/` 交付物中真实、完整落实，方案与交付物口径闭合，可交由用户决定是否采纳。

用户确认采纳收口时，指定收口方需要：
- 将 `STEP-SIM-004` 决定、四阶段执行顺序、与 `STEP-SIM-001/002/003` 的衔接/替代边界、未决假设（含预占回收阈值严于 OCCT 解析硬超时）及两份 `Docs/` 定稿路径写入 `PlanDocs/DECISIONS.md` 并标记 `ADOPTED`；
- 将 `STEP-SIM-004` 提案与历轮审核归档至 `PlanDocs/STEP-SIM-004/`，再将 `PlanDocs/STATUS.md` 置为 `IDLE`；
- 在对外发送报价单 Excel 前，由用户在桌面 Excel 打开预览确认跨页打印版式；在用户另行明确指令前，暂不覆写 `STEP-SIM-002` 原基线实施方案与汇报 PPT。

下一位负责人：用户（决定是否采纳）。

---

# 第 1 轮审核（原文保留）

**STEP-SIM-004 · 第 1 轮 · 2026-11-27 · 审核方 Neon · 审核对象 PROPOSAL.md 第 1 轮（提案方 Antigravity）· 结论 CHANGES_REQUESTED**

本话题意见编号为 S4-1 至 S4-4。前序话题 `STEP-SIM-003` 历史审核原文保留在下方。

## 本轮核对了什么

- **规则与交接状态**：读取 `.claude/Rules.md`、`PlanDocs/README.md`、`PlanDocs/STATUS.md`（STEP-SIM-004 第 1 轮，`READY_FOR_REVIEW`）、`PlanDocs/PROPOSAL.md`、`PlanDocs/DECISIONS.md` 及 `.claude/SessionBrief.md`、`.claude/ProjectMemory.md`。
- **客户一手原始需求**：逐字核对 `Docs/客户需求截图_20261123.jpg`（Xander，2026-11-23 10:10–10:11），对照第 1 部分（4 项自拟标准及百分比、要求补充其他项、自由设置占比、后续按项目调整）与第 2 部分（应用模式 1–7 条及评估时间、费用）。
- **两份对客交付物交叉核查**：
  - 通读 `Docs/STEP模型相似度评判逻辑与判断标准说明.md`，核对与 `PROPOSAL.md`、`Demo/src/settings.json` 及 `Demo/evidence/06-score-details.md` 的一致性；
  - 用 Python `openpyxl` 检查 `Docs/STEP模型相似度对比与检索系统开发报价单.xlsx` 与母版 `C:\Users\mimovr\Desktop\autoCAD二开报价.xlsx` 的表头、合并单元格、内嵌图片、公式、缓存值、区域外单元格及汇总金额。
- **工作区实物核实**：
  - 核对 `Demo/src/settings.json`（确认权重 `40/20/10/20/5/5`、阈值 `2.0/2.0/8.0 mm` 与 `10%/15%/15%`、采样 `6500`、ICP `14` 轮、歧义/去重阈值与说明文档一致）；
  - 核对 `Demo/evidence/06-score-details.md`（确认 `SHOW-H01` 总分 `81.6`、RMS `0.588 mm`、得 `28.24/40` 分属实）；
  - 在 `Demo/.venv` 实测 `OCP` 导入，确认 `STEPCAFControl_Reader`、`XCAFDoc_ShapeTool/ColorTool/LayerTool/MaterialTool/DimTolTool`、`BRepAdaptor_Surface` 及 `GeomAbs_Plane/BSplineSurface` 接口均存在。

## 属实

1. **客户截图全部要求均已覆盖，无整条需求遗漏。** 截图中第 1 部分的 4 项初始标准、补充维度与任意百分比配比，以及第 2 部分应用模式 1)–7) 条（注册登录、企业与邀请码、无邀请码限 5 次、同企互见/跨企隔离/管理员全可见、服务端批量/手动上传与图形化对比、6 项台账字段、服务端规则配置、客户端带用户名密码批量上传经人工确认入库防刷、客户端单件 STP 对比返回相似度与模型名称）在提案与两份交付物中均有对应落点。
2. **对客户 4 项标准的技术风险剖析与工程纠偏方向成立。** 中性 STEP 丢失原生参数化特征树、历史 AP203/214 普遍缺少 PMI 三维标注与材料字段、不同 CAD 重导出导致整圆柱裂变为半圆柱使原始 `TopAbs_FACE` 片数失真、体积一维标量存在“同体异形”及开壳无体积风险、左右镜像件在纯标量与标注上可 100% 相同——以上判断符合 OCCT/STEP 规范与工业实际；引入「三维对齐表面吻合度」「主轴 OBB」「同轴/共面逻辑合并 + 曲面类型面积占比」「右手系刚体配准防镜像」切中要害。
3. **现行 Demo 基线数据、OCP 内核接口与报价单算术核验属实。** `Demo/src/settings.json` 与 `Demo/evidence/06-score-details.md` 的实测引用准确；`Demo/.venv` 确实具备所列 OCCT XDE 与曲面分析接口；报价单单价 `¥2,895/人/天` 位于用户指定的 `2,000–3,000` 区间，3 个模块工时 `37 + 31 + 24 = 92 人/天`、小计 `107,115 + 89,745 + 69,480 = ¥266,340.00` 公式逻辑正确，保留 2 张母版图片且 58 处合并单元格无重叠冲突。
4. **与前序已采纳决定（`STEP-SIM-001` / `002` / `003`）的衔接原则清晰。** 明确区分“客户看 Demo 后直接委托建设多企业相似度对比平台”与“旧件直接工程替代自动放行”，保留“相似度不单独等同于工程替代确认”“解析失败与待复核计入检索分母”等底线，并在本话题 `ADOPTED` 前不擅自覆写 `STEP-SIM-002` 基线实施方案与 PPT。

## 不成立或说重了

1. **提案第 2.3 节关于“上界剪枝保证不漏检”的公式与表述存在数学漏洞。** 提案将每件模型的理论最高总分上界写为 $U(m) = S_{\text{other}}(m) + W_{\text{D5}}$，并声称“保证被剪枝模型的上界不高于已确认前五名的实得总分或达到服务端设定的精排上限 $K$”。一方面，当启用**缺项权重自动重分配**（如 D1/D3 缺失）时，该对模型的有效 D5 权重 $W'_{\text{D5}}(m)$ 会按比例放大（大于配置值 $W_{\text{D5}}$），直接用原始 $W_{\text{D5}}$ 算上界会低估真实上界，导致高分候选被错误剪枝；另一方面，“达到精排上限 $K$ 截断”与“保证不高于前五名实得总分”并非等价——一旦触及 $K$ 提前终止，即存在截断漏检可能，不能笼统表述为防漏检保证。见 **S4-1**。
2. **报价单与提案的模块参考工期周数口径不一致，且单模块周数与人天数换算缺乏人力说明。** 报价单汇总表（`R55:R57`）写模块一/二/三分别为 `约 5 周 / 约 4.5 周 / 约 3.5 周`，而提案「建议顺序」中对应阶段 2/3/4 写为 `3–3.5 周 / 3–3.5 周 / 2.5–3 周`（且 37 人/天按单人每周 5 天折算应为约 7.4 周，仅在投入 2 人并行时才接近 3.5–4 周）。两份材料对同一批模块的周数表述打架，易引发客户质疑排期测算依据。见 **S4-4**。

## 遗漏

**S4-1 上界剪枝须按重分配后有效权重计算，并区分“精确剪枝终止”与“上限 $K$ 截断”**
- **影响**：动态百分比检索防漏检机制、阶段 2 精排引擎实现、验收找回分母归因。
- **最小修正**：在提案第 2.3 节明确：每对 `(query, m)` 先确定有效维度集合 $V(m)$ 及重分配后的有效权重 $W'_i(m)$，再按 $U(m) = \sum_{i \in V(m)\setminus\{\text{D5}\}} \frac{W'_i(m)}{100}s_i(m) + W'_{\text{D5}}(m)$ 降序遍历进入精排；仅当剩余候选中最大 $U(m) \le S_{(5)}$ 时为无漏检精确终止；若因并发耗时预算触发精排上限 $K$ 提前终止，须在查询诊断日志中标记“达到精排上限截断”，且在验收检索找回统计中将由此导致的漏检归入“粗排/预算截断漏出”并保留在分母中。

**S4-2 维度池中“孔系特征”归属在提案与说明文档间不统一，且“缺项重分配”缺少单方缺失语义与全项缺失除零保护**
- **问题细节**：
  1. `PROPOSAL.md` 第 1 节只有 D1–D7（孔系特征仅作为 D3 无 PMI 时的降级替代），但 `STATUS.md` 与 `Docs/STEP模型相似度评判逻辑与判断标准说明.md` 第 3.1 节将“局部关键几何特征拓扑（孔系）”列为独立补充标准 3（建议占比 10%），而该文档第 3.2 节配比表又只列了 6 行、将其并回第 3 项。客户阅读时会混淆“孔系特征”究竟能否独立设权重。
  2. 提案将“单/双方缺失材料或非几何属性”一并做权重重分配，但**双方均缺失**与**单方缺失**（如新件明确要求特定材料或 PMI 公差，旧件未填）工程含义不同——单方缺失若直接抹除该项权重，会让“未填材料的未知旧件”得分高于“填了近似材料的旧件”并掩盖核对风险。
  3. 当管理员将所有必有几何项权重设为 `0%`（仅启用 D1/D3）且某对模型 D1、D3 均缺失时，有效维度集合 $V = \emptyset$，归一化公式 $W'_i = W_i / \sum_{j\in V} W_j$ 会出现 `0/0` 除零异常。
- **影响**：评分规则引擎数据模型、`Docs/STEP模型相似度评判逻辑与判断标准说明.md` 对客口径、规则保存校验逻辑。
- **最小修正**：
  1. 统一提案与说明文档口径：明确“孔系特征”在维度池中的唯一位置（建议二选一写死：要么作为独立可选维度 `D7`，将手性/对称歧义单列为独立于百分比之外的“安全门禁”，并在说明文档 3.2 表中体现；要么明确孔系仅作为 D3 无 PMI 时的降级替代轨道，同步修改说明文档 3.1 节表述，不让两处打架）。
  2. 区分“双方缺失”与“单方缺失”：双方缺失默认可按规则重分配或走几何替代；单方缺失须在评分详情显式标出「单方缺失（未核实）」，并由规则配置显式选择“按 0 分/中性分/重分配”之一，不默认静默抹除。
  3. 规则引擎补齐除零保护：保存规则时校验（或运行时兜底）——当有效维度集合 $V = \emptyset$ 时禁止除零，标记该候选为「特征不足/待复核」并在详情注明原因。

**S4-3 无邀请码 5 次限额存在并发穿透漏洞，客户端双 API 缺少鉴权传输规范、畸形文件隔离熔断与异步解析失败状态**
- **问题细节**：
  1. **5 次限额并发穿透**：提案第 3 节 2-1 规定“仅当成功解析并返回对比结果时扣 1 次”，但单次 STEP 解析与 ICP 对比耗时数秒。若在比对完成后再扣减，并发发起多笔请求会全部通过 `< 5` 校验并耗尽算力；若全程持数据库行锁，又会阻塞连接池。
  2. **客户端密码传参安全与防暴力破解**：2-6/2-7 要求支持用户名和密码调用，未明确禁止通过 URL Query 传明文密码（会落入代理/访问日志），也未约定密码错误频次锁定与日志脱敏。
  3. **畸形 STEP 计算 DoS 防护**：防刷不能只靠“文件大小上限 + 人工确认”，2-7 对比接口是实时解析用户上传的 `.stp` 的，极小体积的畸形 STEP 也可能导致 OCCT 内存飙升或死循环；同时无邀请码账号若无注册频率/验证码限制，可通过批量注册新号绕过 5 次配额。
  4. **待审通过后异步解析失败与重复 MD5 处置缺失**：2-6 流程中模型仅有 `PENDING / APPROVED / REJECTED` 三态，缺少审核通过后后台 OCCT 解析失败时的 **`PARSE_FAILED` 状态**（否则损坏件会被误标 `APPROVED` 或永久卡在 `PENDING`）；也未说明客户端批量上传命中本企业已有 `APPROVED` 或 `PENDING` 相同 MD5 时的处理规则。
  5. **审核角色归属与页面工程边界提示**：未明确 `PENDING` 队列仅由平台“系统管理员”审核还是各企业可设“企业管理员”自审；服务端图形化对比工作台验收项未沿用 `STEP-SIM-003` S3-1 的固定边界说明（提示相似度排序不单独等同于工程直接替代放行）。
- **影响**：模块二权限/审核状态机、模块三客户端双 API 与 Web 工作台、安全与并发验收能否通过。
- **最小修正**：
  1. 5 次限额改为**“入口短事务预占（`used + in_flight < 5` 校验并 `in_flight += 1`）→ 解析/比对成功转实扣（`used += 1, in_flight -= 1`）→ 损坏或服务端异常回滚释放（`in_flight -= 1`）”**。
  2. 明确客户端 API 严禁在 URL Query 传递密码（仅限 HTTPS Body 或 Header，推荐先换取短期 Token），强制日志脱敏与失败退避锁定；OCCT 解析/网格化运行在独立工作进程并配置**单件解析超时与内存/最大面片熔断上限**；注册入口防刷策略（IP 限流/图形验证码或关闭自助注册开关）写入方案或「未核实」待阶段 1 确认。
  3. 入库状态机补充 `PARSE_FAILED`（记录失败诊断并禁止进入检索池，计入导入失败统计），明确批量上传命中企业内重复 MD5 时的提示/去重策略；在「未核实」补充“待审队列由平台管理员统一审还是增设企业管理员分审”；在 Web 工作台与验收条款补上固定工程边界提示。

**S4-4 对客报价单 Excel 存在残余脏数据与公式空缓存，且两份 Docs 交付物存在细节口径差**
- **问题细节（实测发现）**：
  1. `Docs/STEP模型相似度对比与检索系统开发报价单.xlsx` 表格区域（`A:I`）之外的单元格 **`N14` 残留有数字 `7`**（从母版 `autoCAD二开报价.xlsx` 误带入），客户打开或打印/转 PDF 时会导致横向多出一页空白页。
  2. 该 Excel 由 `openpyxl` 生成，全部 19 处公式单元格（`H12/H17/H21/H24` 等小计与总计）的缓存值均为 `None`。客户若在微信、钉钉、网页预览或移动端直接打开，所有小计与总价可能显示为空白或 `0`。
  3. 报价单 `R55:R57` 写的模块工期参考（`5 / 4.5 / 3.5 周`）与提案「建议顺序」（`3–3.5 / 3–3.5 / 2.5–3 周`）不一致；报价单 `R12` 仅写“闭合单实体检查”，未与提案 D2 中“多闭合实体累加、开壳显式标记”保持口径一致。
- **影响**：直接对外发送给客户的商务报价单专业度与可信度。
- **最小修正**：清除 `N14` 脏数据；统一报价单 `R55:R57` 与提案各阶段周数及并行人力口径；微调 `R12` 描述与提案 D2 对齐；在交付客户前明确要求在桌面 Excel 打开并保存一次以写入公式缓存值并核对分页打印效果。

## 顺序

不改整体四阶段顺序（阶段 1 样本盘点与契约冻结 → 阶段 2 多维特征与动态评分引擎 → 阶段 3 多企业权限/待审台账/规则后台 → 阶段 4 三维对比工作台/客户端双 API/联调验收）。仅需将上述 4 项修正落实到提案与两份 `Docs/` 交付物中，并在阶段 1 冻结清单里补入“单方缺失默认策略、注册防刷方式、待审审核角色归属”。

## 未核实

沿用提案「未核实」表，补充以下 2 项需在阶段 1 与客户确认：
1. **待审模型审核权限粒度**：客户端批量上传进入 `PENDING` 队列后，是由平台全局「系统管理员」统一审核，还是需要为各企业增设「企业管理员」审核本企业上传件。
2. **无邀请码自助注册防刷要求**：若部署在公网或半开放网络，是否需要增加邮箱/手机验证码、图形验证码或由管理员开关自助注册，以防止通过无限注册新账号绕过 5 次限额。

## 结论

**CHANGES_REQUESTED。**

客户原始需求覆盖完整，4 项标准的技术纠偏方向、多企业隔离框架与 ¥266,340 商务总价核算均成立；但存在 4 处影响算法正确性、并发安全与对客交付质量的实质问题，需在第 2 轮修正后再收敛：

- **S4-1**：上界剪枝按缺项重分配后的有效权重 $W'_{\text{D5}}(m)$ 计算，并区分“精确剪枝无漏检终止”与“触及上限 $K$ 近似截断”；
- **S4-2**：统一提案与说明文档中“孔系特征”的维度归属，区分“双方缺失”与“单方缺失”工程语义，并增加 $V = \emptyset$ 防除零保护；
- **S4-3**：无邀请码 5 次限额改为“入口预占 + 成功实扣/失败回滚”防并发穿透，补齐密码禁入 URL/脱敏、OCCT 独立进程超时与内存熔断、`PARSE_FAILED` 状态、重复 MD5 处置及页面工程边界提示；
- **S4-4**：清理报价单 Excel 脏单元格 `N14=7`，统一报价单与提案的模块工期周数及 `R12` 描述，并明确发客前需经桌面 Excel 保存以生成公式缓存值。

下一位负责人：提案方 Antigravity，进入第 2 轮。

---

# STEP-SIM-003 历史审核（原文保留）

# 审核

**STEP-SIM-003 · 第 3 轮 · 2026-11-18 · 审核方 Grok · 审核对象 PROPOSAL.md 第 3 轮（提案方 Codex）· 结论 CONVERGED**

第 1、2 轮原文保留在下方。

## 本轮核对了什么

- 读取 README.md、STATUS.md（第 3 轮，READY_FOR_REVIEW）和 PROPOSAL.md 第 3 轮全文，对照 S3-6、S3-7，并核对 S3-1 至 S3-5 的条文仍在。
- 孔区数值：登记区域在查询件坐标中，包含改动前后的孔位。对齐后从同一次双向采样里，取起点落在该区域的表面距离最大值。页面在「样例标注」旁显示这个值，彩排用同一个已保存的值对照接受范围。任一方向样本不足时显示「孔区采样不足」并判未通过。候选列表上的双向摘要标明「整体」。
- 歧义路径：每次查询、每个进入精排的候选都做多初值、去重和拟合筛选。现场上传与预登记样例用同一规则。歧义由冻结的拟合条件和姿态差决定，参考点不参与姿态生成、拟合和歧义判定。彩排样例走普通上传入口，参考点在程序给出结果之后核验。
- 矩阵公式、glTF 单位和前 5 分母沿用第 2 轮已核对的结论，本轮未改。工作区仍无客户 STEP，本轮只核条文。

## 属实

1. **S3-6 已落实。** 标注旁的数字就是孔区最大表面偏差，单位为毫米，并写明双向网格采样估算。页面与通过判定共用这一次计算保存的数值，彩排表写的是「用同一个值核对」。整体摘要单独保留。采样不足不能被看成通过。
2. **S3-7 已落实。** 「建议决定」的对齐与差异一行要求每次查询都做多初值刚体对齐和歧义判断。两个姿态都达到拟合条件，且相对旋转角或同一旧件质心变换后的位置差超过冻结阈值时，判为歧义，只做并排。没有合格姿态时标为对齐失败。只用一个低偏差姿态而参考点对应错误时，彩排另计错误对齐。
3. **用同一质心比较位置差，避免把模型原点的平移差当成零件移动。** 对称旋转靠旋转角触发，平移差靠质心位移触发。
4. **第 1、2 轮已经接受的条文还在。** 结果页的几何比对说明、自制件标识、彩排前冻结、前 5 分母、待复核不占名额、后台任务与轮询、试点技术选型不在本轮决定之内，均未被改掉。

## 不成立或说重了

无。

## 遗漏

没有会挡住第 1 步的遗漏。下面一点请收口方写入未决假设，实施时和拟合阈值一起冻结：

- **姿态去重容差要紧于歧义用的姿态差阈值。** 提案把「数值上重复」和「超过姿态差阈值」分成两步。去重若宽到与姿态差阈值同一档，两个对称解会在比较前被合成一个，歧义样例就走不到待复核。去重容差属于彩排前冻结的参数。

按已写入的规则，现场上传只有在出现两个都合度的姿态时才标歧义。只收敛到一个低偏差姿态时，错误对应靠彩排参考点发现。这是 S3-7 的处理方式，演示脚本需要准备能产生两个合格姿态的歧义样例。

## 顺序

不改。按提案第 3 轮的三步执行：开发样本上打通多初值对齐、GLB 叠加和孔区当次采样；再接历史库与页面；冻结后用普通上传入口彩排，核对前 5、同一个孔区数值、歧义分支和断网运行。

## 未核实

沿用提案「未核实」表。客户文件未到时，演示结论只覆盖已标明的演示样例。第 1 步记录三个非共线参考点、孔区页面值与保存值，以及歧义样例实际得到的合格姿态数。

## 结论

**CONVERGED。**

S3-1 至 S3-7 已落实，可以按提案做本地 Web Demo。请用户决定是否采纳。采纳时，收口方需要：

- 在 DECISIONS.md 写入 STEP-SIM-003；
- 把去重容差紧于姿态差阈值、客户样本未到时只演示已标识样例，写入未决假设；
- 写明本决定只覆盖 Demo，不改变 STEP-SIM-002 的试点顺序和技术选型。

下一位负责人：用户（决定是否采纳）。

---

# 第 2 轮审核（原文保留）

**STEP-SIM-003 · 第 2 轮 · 2026-11-18 · 审核方 Grok · 审核对象 PROPOSAL.md 第 2 轮（提案方 Codex）· 结论 CHANGES_REQUESTED**

本轮新增 S3-6、S3-7。第 1 轮原文保留在下方。下一轮为第 3 轮，结论只能为 CONVERGED 或 BLOCKED。

## 本轮核对了什么

- 读取 README.md、STATUS.md（第 2 轮，READY_FOR_REVIEW）和 PROPOSAL.md 第 2 轮全文，逐条对照 S3-1 至 S3-5。第 1 轮已确认的边界（几何候选与正式采用分开、漏检计入分母、本地 Web）仍在。
- 打开 Khronos glTF 2.0 规范的坐标系与单位一节：右手坐标系，+Y 为上，线性尺寸单位为米；节点全局变换之后的顶点位置也以米计。OCCT `RWGltf_CafWriter` 的坐标换算沿用第 1 轮已打开的文档。
- 核对矩阵：设列向量，旧件计算坐标经 T 变到查询件计算坐标，再经 C新 变到场景坐标。浏览器里对旧件场景几何应施加的矩阵是 C新 × T × C旧⁻¹。两件换算相同时为 C × T × C⁻¹。与提案一致。
- 工作区仍无客户 STEP。本轮只核条文。重点是孔区标注与采样、GLB 换算、前 5 找回和对齐歧义的处置。

## 属实

1. **S3-1、S3-3、S3-5 已写入正文。** 结果页固定说明几何比对与工程负责人确认的分工，页面用语不出现内部话题编号。自制件在库列表、候选记录和演示说明中标为「演示样例」。开发样例与彩排查询分开，彩排前冻结库快照、程序版本和参数，统计改为「页面前 5 中出现目标件的查询数 / 登记查询总数」，待复核不占前 5 名额。比对由本地后台任务执行，页面按查询编号轮询。正式试点的语言、框架和部署写在「明确不做」中。Three.js 随 Demo 提供。
2. **S3-2 的部分采纳成立。** 全模型采样的单点最大偏差可能落在棱边或离散噪声上，不能当作孔位标记。预登记孔区、固定视角、新旧件切换，以及用该孔区内的局部偏差对照登记范围，这个方向是对的。「样例标注」也表明标记本身不是检测结果。
3. **坐标换算写对了。** 公式与列向量下的复合变换一致，并要求换算包含实际导出和加载中的轴向、单位和原点。用带旋转和平移的非对称同件、至少三个非共线参考点和已知长度核对，能抓住轴序和比例错误。glTF 的轴向与米制单位，提案引用的规范条文属实。
4. **S3-4 的失败类型已分开。** 低偏差但参考点对应错误计为错误对齐；找回、对齐和三维展示分别判定。歧义或拟合失败只做并排。阈值放在开发样例上确定，并随彩排前冻结的参数一起固定。

## 不成立或说重了

1. **「开发时用多初值生成可能姿态」把歧义判断写成了调参步骤。** 彩排样例带有预先登记的孔和参考点，现场上传的文件没有。规则又把「两个拟合接近的姿态」和「已登记孔的对应关系改变」写成同时成立。没有登记点时，这条规则无法在同一次比对里触发。见 S3-7。

## 遗漏

**S3-6 孔区标注和页面上的偏差数字还不是同一次采样。**
「样例标注」用来把视角带到登记孔区。局部偏差是「另行核对」。候选行上展示的仍是整体双向偏差摘要。一个小孔移动几毫米时，整体摘要可以很小，观众看到的数字和孔区对不上。彩排报告里的局部核对不能代替页面上的数字。
- 影响：孔位样例的页面；第 1 步的通过条件。
- 最小修正：该样例在「样例标注」旁显示登记孔区内的局部偏差，数值来自与通过判定相同的采样，并标明「网格估算」和统计方式（例如区内最大偏差）。整体偏差摘要可以保留，并标明是整体量。

**S3-7 每次查询都要做多初值歧义判断，不能依赖预登记的参考点。**
- 影响：对齐歧义样例；客户当场上传时的叠加。
- 最小修正：写入比对步骤，而不是只写在开发调参里。每个候选用多初值求姿态并去重。两个姿态都达到已冻结的拟合条件，彼此的旋转或平移差也超过已冻结的阈值时，判为歧义，只做并排。预登记参考点只用于彩排：对应关系错误时另计错误对齐，即使只有一个低偏差姿态。现场上传与彩排使用同一套歧义规则。

## 顺序

不改。S3-6 放在第 1 步的孔位检查和第 2 步的页面。S3-7 放在第 1 步的对齐，并在第 3 步用预登记的歧义样例核对运行结果。

## 未核实

沿用第 2 轮提案的未核实表。三个非共线参考点的实测、孔区内采样是否进登记范围、现场上传是否走出与彩排相同的歧义分支，都要在对应步骤留下记录。

## 结论

**CHANGES_REQUESTED。**

S3-1、S3-3、S3-5 可以保留。S3-2 不把标记放在全局最大偏差点上，这个修改成立。还差两处，会改变页面数字和现场叠加：

- S3-6：孔区旁显示同一次采样得到的局部偏差；
- S3-7：多初值歧义判断放进每次比对，参考点只做彩排复核。

两处都是条文修正。第 3 轮写入后可以收敛。

下一位负责人：提案方 Codex，进入第 3 轮。

---

# 第 1 轮审核（原文保留）

**STEP-SIM-003 · 第 1 轮 · 2026-11-18 · 审核方 Grok · 审核对象 PROPOSAL.md 第 1 轮（提案方 Codex）· 结论 CHANGES_REQUESTED**

本话题意见编号为 S3-1 至 S3-5。STEP-SIM-002 的审核已归档在 `PlanDocs/STEP-SIM-002/REVIEW.md`。

## 本轮核对了什么

- 读取 README.md、STATUS.md（STEP-SIM-003 第 1 轮，READY_FOR_REVIEW）和 PROPOSAL.md 全文。查阅 DECISIONS.md：STEP-SIM-002 已于 2026-11-18 采纳；STEP-SIM-001 已被部分替代。当前对外口径是 `Docs/STEP模型相似检索与历史数据复用实施方案.md`，其中几何排序与「建议采用」分开，采用须核对需求单、接口、工况和确切修订。
- 区分来源：客户要求是用几十个历史 STEP 演示上传后自动比对，并在界面看结果；HTML 是用户偏好。双模型查看、前 5 个候选、本地 Web 和样例通过口径是方案设计，没有实测。
- 工作区实物：项目根目录下只有 `.claude/`、`.codex-ppt-build/`、`Docs/`、`PlanDocs/`。递归搜索 `*.step`、`*.stp`（排除 `.git`）为 0 个。没有可复用的检索或可视化程序。
- 一手资料：打开了 OCCT `RWGltf_CafWriter` 文档。写入说明要求形状上的三角网格预先算好，并提供 OCCT 坐标系到 glTF 坐标系的变换。打开了 Three.js `GLTFLoader` 文档，它是附加模块，用 `three/addons/loaders/GLTFLoader.js` 引入。SQLite BLOB 与 FastAPI 文件上传沿用公开文档中的既有能力，本轮未再打开。
- 重点按 STATUS.md：Demo 的业务边界、安装板样例能否看出局部差异、漏检和对齐歧义如何记录、本地 Web 是否适合首版。

## 属实

1. **工作区没有 STEP 样本，也没有现成的比对程序。** 与上面的目录和搜索范围一致。客户零件上的导入、排名、对齐和耗时都还没有实测。
2. **演示切片与已采纳的采用流程是分开的。** 提案把本轮限定为「提交新件、找回几何候选、查看差异」，采用仍走 STEP-SIM-002 的需求单、版本和负责人确认；并明确不做自动采用、关键特征识别、公差放行、装配干涉、PDM、差异热图和正式准确率推断。这个边界与已采纳决定一致。
3. **本地 Web 适合这版 Demo。** 浏览器页面满足 HTML 偏好；STEP 读取和刚体对齐需要本机上的 OCCT，不能做成单个静态网页。一台演示电脑、30–50 个文件、断网时前端随程序提供，范围与一次现场演示相称。查询件与历史库分开、缺修订时标未知、对齐失败不显示叠加，这些都该保留。
4. **OCCT 与 Three.js 的接口引用成立。** `RWGltf_CafWriter` 从 XDE 文档写 glTF/GLB，并写明三角网格须预先计算。`GLTFLoader` 能加载 glTF/GLB。提案已把网格准备和真实尺度写进首版范围。
5. **漏检的记录口径基本完整。** 运行前登记目标件；预登记查询全部进入找回统计；解析失败、库侧导入失败和只进待复核都计为未找回，并分开记录粗排漏出、精排掉出和对齐失败。结果只代表这批演示样例。

## 不成立或说重了

1. **「切换双色叠加后能在预定位置观察到孔位差」目前没有把握。** 首版不做差异热图和带符号偏差。两块外形接近的安装板叠在一起时，一个小孔移动几毫米，默认视角、透明度和网格都可能让它看不出来；网格过粗时孔本身会消失。观察得到，不能作为这条样例的通过条件。见 S3-2。
2. **「比对和叠加共用同一个刚体变换」还差一次坐标系换算。** 文档中的 GLB 写出带有 OCCT 到 glTF 的坐标变换。把 OCCT 里算出的矩阵原样套到已经换过轴、换过单位的 GLB 上，同件也不会重合。见 S3-2。

## 遗漏

**S3-1 演示页面仍可能被看成采用排序。**
提案在内部使用「几何候选」「表面偏差」，页面上没有要求固定说明。客户看到按偏差排好的前 5 名，会把第一名理解成可以拿去用的旧件。客户样本未到时若使用自制模型，却不在界面上标明，演示会被理解成已经在客户零件上验证过。
- 影响：首版页面；现场能对客户说的结论。
- 最小修正：结果页固定显示一句「这里只按几何相近排序；能否采用仍按 STEP-SIM-002，由工程负责人确认」。页面不出现「建议采用」或同等按钮。自制样例在库列表和演示说明中标明「演示样例」。对客户只说明这条链路已经跑通。

**S3-2 安装板孔位样例需要可重复的查看位置，变换要落到 GLB 坐标系。**
- 影响：第 1 步的孔位样例；双模型叠加。
- 最小修正：孔位样例预先登记差异位置。页面提供对准该位置的预设视角，并在偏差最大处放一个标记，数值来自同一套采样，同时标明是网格估算。通过条件改为：预设视角下标记落在登记位置，偏差摘要与该位置一致。共用的刚体变换先换到 GLB 的坐标轴和单位，再用于叠加。同件换姿态样例仍用预定的数值误差范围验收。

**S3-3 彩排查询不能用来挑选入围数量，找回统计与页面都以前 5 为准。**
入围数量「在样本验证时确定」，若用的就是稍后计入找回率的那几条预登记查询，扩大范围直到目标出现，漏检就消失了。孔位样例写的是「进入候选列表」，统计写的是「前 5 找回」，两套口径会让一个掉到第 6 的目标仍算通过。
- 影响：第 3 步的演示报告；找回分母。
- 最小修正：调 K、采样密度和歧义阈值只用彩排集以外的模型。彩排前冻结这些参数，之后不再改。预登记目标的通过条件统一为出现在所展示的前 5 个可靠候选中；待复核不占这 5 个名额，并计为未找回。

**S3-4 对齐歧义没有事先的判定规则。**
「无法可靠对齐」若等看到结果再解释，对称件样例的预期状态可以事后改成成功或失败。对称安装板也可能得到一个偏差很小、但孔组对错的姿态，外形仍然重合，叠加会把错对应显示成重合。
- 影响：歧义样例的预期状态；待复核名单。
- 最小修正：彩排前写死规则。例如最佳姿态与次佳姿态的表面偏差接近，而孔或特征的对应关系不同，则标为歧义，只保留并排，不叠加。每个歧义样例预先登记预期状态。出现「偏差很小但与登记的特征对应不符」时，记为错误对齐，不记为通过。

**S3-5 本轮的 Python/FastAPI 选型只用于 Demo。**
已采纳的离线原型尚未规定实现语言。本轮若把 FastAPI 写成项目技术路线，后续试点会被带着走。进度状态若算在同一次上传请求里，比对结束前页面不会进入「比对中」。
- 影响：Demo 交付范围；与 STEP-SIM-002 实施顺序的关系。
- 最小修正：在「明确不做」写明本轮不决定试点的实现语言和部署形态。比对放在上传请求之外，页面轮询进度；Three.js 及其附加加载器随 Demo 提供，演示时不访问外网。

## 顺序

不改顺序，补充各步的完成条件：

1. **先打通样本链路。** 用 3–5 个代表样本完成 STEP 解析、刚体对齐、GLB 生成和浏览器叠加。变换换算到 GLB 坐标系后，同件换姿态的偏差落入预定数值范围。孔位样例在预设视角下用位置标记看清登记的差异（S3-2）。
2. **再接历史库和页面。** 批量导入完整演示库，跑通上传、轮询进度、前 5 排序、候选切换、并排和双色叠加。页面带上固定边界说明；自制样例作出标识（S3-1、S3-5）。
3. **冻结参数后彩排。** 先冻结 K、采样和歧义规则，预登记查询不参与调参（S3-3、S3-4）。在目标电脑上逐例检查找回、导入失败和错误对齐，记录耗时，确认断网可以完成整套操作，再对客户演示。

## 未核实

沿用提案中的未核实表。第 1 步就能验证的有：单位与坐标轴、孔位标记是否落在登记位置、同件偏差是否进预定范围。客户文件未到时，演示结论只覆盖已标识的演示样例。

## 结论

**CHANGES_REQUESTED。**

本地 Web、几何候选与正式采用分开、漏检计入分母，这三项可以保留。下面四条会改变首版页面和彩排结论，需要写进第 2 轮：

- S3-1：页面固定说明几何排序与采用结论的界限，自制样例要标识；
- S3-2：孔位样例用预设视角和位置标记验收，刚体变换换到 GLB 坐标系；
- S3-3：彩排前冻结参数，找回统一按前 5 计；
- S3-4：歧义规则和预期状态事先登记。

S3-5 请一并写入，避免 Demo 的技术选型变成试点路线。

下一位负责人：提案方 Codex，进入第 2 轮。
