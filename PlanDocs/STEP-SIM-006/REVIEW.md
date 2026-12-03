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
