# 当前独立代码审核记录

## STEP-SIM-006 Step 3 · 第 1 轮独立审核 · 2026-12-04

- **结论**：`APPROVED`（`STEP-SIM-006` Step 3 范围全部闭环，无未解 P0/P1/P2，可进入 Step 4）
- **审核分支与范围**：`apple-ui` 分支，限定 `STEP-SIM-006` Step 3（[alignment_d5.py](../Platform/backend/app/geometry_engine/alignment_d5.py)、[test_alignment_d5.py](../Platform/backend/tests/test_alignment_d5.py)、Step 2 归档完整性及本轮 CRDocs 交接）。

### 问题清单

本轮未发现 P0、P1 或 P2 问题。

### 独立核对与实测证据

1. **向量化算法与数学等价性核对（通过）**
   - **活跃初值掩码与独立截尾**（`alignment_d5.py:275-290, 360-396`）：每轮仅对 `active` 初值执行对应点查询与姿态更新，各初值独立按前/反向执行 90% 截尾（`argpartition`），写回当轮更新后按 `~(motion < _STOP_MM)` 退出掩码。
   - **批量 AABB 查询与 `< 10,000` 点边界**（`alignment_d5.py:23, 257-272, 407-423`）：拟合每轮两方向各合并查询一次（最多 `24 × 320 = 7,680` 点）；全表面精算经 `_squared_distances` 按 `_CLOSEST_BATCH_POINTS = 9_999` 分块并按原顺序拼接，严格不跨过 `libigl` 10,000 点隐式多线程阈值。
   - **批量 SVD 定秩求解**（`alignment_d5.py:315-338`）：堆叠 `(N, 576, 6)` 调用 `np.linalg.svd(full_matrices=False)`，按 `values > 1e-8 * values[:, :1]` 定秩（全零雅可比安全判为不满秩），满秩初值由 SVD 因子直接求解，未改用法方程；不满秩初值逐个回退 `_point_update` 点到点 SVD。独立探针验证全退化（含全零法向）批量输入安全返回有限正交矩阵。
   - **纯 NumPy Rodrigues 与 `atan2` 姿态角**（`alignment_d5.py:222-230, 293-305`）：半角展开 Rodrigues 在 $\theta \le 10^{-3}$ 采用 4 阶偶次级数，独立 100 组随机（含零角与 $10^{-7}$ 极小角）探针对照 `scipy.spatial.transform.Rotation.from_rotvec` 最大误差 `0.000e+00`；`_pose_distance` 通过反对称部分 `vee(R - R^T)` 与迹用 `atan2` 计算，零角、`0.05°` 及近 `180°` 达双精度 `1e-15`。
   - **用户授权的兼容路径**（`alignment_d5.py:96-97, 245-254, 341-395`）：预计算三角形重心坐标梯度 `edge_gradients`，检测保留点落在边/顶点（`1e-9`）或 90% 截尾边界距离并列（`1e-10`）；首轮命中直接转旧算术路径，后续轮次命中移出并在主循环后从原始 `seeds` 重算，确保已分叉舍入误差不带入兼容求解。

2. **D5 定向单测独立复跑（通过）**
   - 命令：`Push-Location Platform/backend; ..\..\Deploy\venv\Scripts\python.exe -m unittest -v tests.test_alignment_d5`
   - 结果：10/10 全绿（`14.796 s`），覆盖活跃掩码与全量分块、边界并列从原初值重算、混合秩批量 SVD 回退、零角/`0.05°`/近 `180°` 姿态角精度，以及原有拆分、镜像、开壳、闭合异形跳过、简并 OBB 保护、缺字段、Demo 对称件与 30° 简并 $C_2$ 法兰红线。

3. **39 件基准对照 Step 1 基线独立复跑（数值等价性 100% 通过）**
   - 以 Step 1 第 2 轮独立审核基线（`step-sim-006-audit-r2-baseline-39.json`）复跑：`step3_rc=0`、`vault_diff=0`（`Deploy/vault` 180 个文件零变化）、`comparison = {"absolute_tolerance": 1e-09, "changed_candidates": [], "ranking_equal": true}`。
   - 独立逐件比对 39 件的 5 项判定字段、双向 RMS/P95/Max、`transform_mm`、`scene_matrix` 与 `mirror_diagnostic`，相对 Step 1 基线的最大绝对差均为 `0.000e+00`；镜像诊断保持 `6` 次执行 / `32` 次跳过；AABB `closest` 调用由 Step 2 的 `32,106` 次降至 `1,444` 次（下降 `95.5%`）。
   - 注：本次审核将基准与 D5 单测并行执行存在 CPU 争抢，单任务净耗时裁决留待 Step 4 独立空载复测。

4. **工程门禁与归档检查（通过）**
   - Step 2 活动记录已完整归档至 [Step 2 归档](archive/2026-12-04_STEP-SIM-006-Step2_闭合体镜像诊断条件触发/INDEX.md) 并登记 [archive/INDEX.md](archive/INDEX.md)；
   - `compileall` 退出码 `0`；`alignment_d5.py` 462 行、`test_alignment_d5.py` 302 行（全库最高 831 行，远低于 1000/1500 上限）；`git diff --check` 通过；未触碰冻结的 `Demo/` 目录；本轮未修改任何业务代码。

### 验证边界

- 本机 39 件部署库的 1,080 个初值均在首轮命中了保守兼容路径，因此 39 件实测覆盖批量 AABB 查询与兼容求解，批量 SVD 覆盖率由定向单测与数学探针验证；Step 4 独立空载复测时需客观评估 P2-a + P1-a 的真实端到端提速收益并按 `STEP-SIM-006` 裁决口径作出是否进入 Step 5 的判断。
- 客户真实 STEP 样本集与目标部署环境仍待后续阶段验证。

### 下一步提示词（进入 Step 4，发给执行者）

```text
STEP-SIM-006 Step 3 已独立审核通过（APPROVED）。请先按 CRDocs/README.md 归档 Step 3 活动记录，再按 .claude/Plan.md 的 Step 4 执行全链路空载复测与提速裁决：
1. 在无并发重任务争抢的空载环境下，使用 Deploy/venv 运行 Step 1 基准脚本（对照 Step 1 基线报告），汇总 Step 1 -> Step 2 -> Step 3 的全链路分段对比数据：单候选精排中位/最大耗时、39 件总精排与总基准耗时、closest vs Python 占比、镜像跳过率、closest 调用次数与兼容路径命中情况；
2. 按 STEP-SIM-006 裁决口径给出明确结论（有相似件命中剪枝是否可在 sync_wait_timeout=25s 内返回、跑满 K 是否安全走 202 轮询；本话题提速部分是否收尾并直接进入 Step 5，或是否需另立新话题评估等价并行，不重提 P2-b）；
3. 将完整实测数据、裁决依据与验证边界写入 IMPLEMENTATION.md，更新 STATUS.md 为 READY_FOR_REVIEW 交由独立审核。
```
