# 当前独立审核记录

## STEP-SIM-006 Step 2 · 第 1 轮独立审核 · 2026-12-04

- **结论**：`APPROVED`（`STEP-SIM-006` Step 2 范围全部闭环，无未解 P0/P1/P2，可进入 Step 3）
- **审核分支与范围**：`apple-ui` 分支，限定 `STEP-SIM-006` Step 2（[alignment_d5.py](../Platform/backend/app/geometry_engine/alignment_d5.py)、[test_alignment_d5.py](../Platform/backend/tests/test_alignment_d5.py)、Step 1 归档完整性及本轮 CRDocs 交接）。

### 问题清单

本轮未发现 P0、P1 或 P2 问题。

### 独立核对与实测证据

1. **只读不变量提取与保守跳过逻辑核对（通过）**
   - `alignment_d5.py:40, 97-138`：冻结 `_Surface` 新增 `rigid_invariants` 只读元组；`_read_rigid_invariants` 严格要求 `d2_volume.volume_available is True`、`topology.is_open_shell is False`、`dims_sorted_mm` 长度为 3 且降序排列（与 `features_d6_d7.py:39` 一致）、5 项数值均非 `bool` 且为有限正实数；缺字段或非法值安全返回 `None`，不抛 `ValueError`。
   - `alignment_d5.py:168-182`：仅在 `not disagreements and best.key[0] >= limits.mirror_margin_mm` 且 `not accepted` 且 `_invariants_mismatch(query, candidate)` 为真时跳过镜像 ICP，设置 `mirror_skip_reason = "INVARIANT_MISMATCH"` 并保持 `review_reason = "ALIGNMENT_FAILED"`、`mirror_diagnostic = None`、`transform_mm = None`、`scene_matrix = None`；右手系有合格姿态、对称歧义或任一方不可比较时绝不跳过。
   - **简并 OBB 保护**：任一方相邻 OBB 边相对差 `<= 0.20`（分母取较大值）时仅按体积与面积判定，不再因简并主轴旋转产生的 OBB 边长差异误跳过镜像诊断。
   - **不落库边界**：核对 `trial_job.py:83-91` 与 `align_surfaces` 全部调用点，持久化映射仅取 `scene_matrix` 写入 `align_matrix_json`，`mirror_skip_reason` 仅留内存返回，不写入数据库。

2. **D5 定向单测独立复跑（通过）**
   - 命令：`Push-Location Platform/backend; ..\..\Deploy\venv\Scripts\python.exe -m unittest -v tests.test_alignment_d5`
   - 结果：6/6 全绿（`11.100 s`），完整覆盖拆分网格、手性镜像、开壳镜像不跳过、闭合异形件跳过（通过 `patch` 实证仅执行 `reflect=False`）、简并 OBB 保护、缺不变量字段不报错不跳过、Demo 对称件及 30° 简并 $C_2$ 方形法兰红线。

3. **39 件基准对照 Step 1 基线独立复跑（通过）**
   - 以 Step 1 第 2 轮独立审核基线（`step-sim-006-audit-r2-baseline-39.json`）复跑：`step2_rc=0`、`vault_diff=0`（`Deploy/vault` 180 个文件零变化）、`comparison = {"absolute_tolerance": 1e-09, "changed_candidates": [], "ranking_equal": true}`。
   - 逐件核对跳过集合：实际跳过 `32` 次（`mirror_runs: 38 -> 6`，`actual_skips: 0 -> 32`），32 个模型 ID 与 Step 1 预测集合 100% 一致；被跳过件均满足 `mirror_ran=False`、`mirror_skip_reason="INVARIANT_MISMATCH"`、`mirror_diagnostic=None`、`review_reason="ALIGNMENT_FAILED"`，其余 7 件均满足 `mirror_skip_reason=None`。
   - 独立实测提速：
     - 39 件单候选精排中位数：`3.029 s -> 1.637 s`（下降 `46.0%`）；
     - 实际跳过的 32 件中位数：`3.015 s -> 1.604 s`（下降 `46.8%`）；
     - 39 次 `align_surfaces` 总耗时：`118.279 s -> 74.372 s`（下降 `37.1%`）；
     - 含冷热 OCCT 提取的基准总耗时：`121.323 s -> 77.936 s`（下降 `35.8%`）；
     - AABB `closest` 调用次数：`55,070 -> 32,106`（减少 `22,964` 次）。

4. **工程门禁与归档检查（通过）**
   - Step 1 两轮活动记录已完整归档至 [Step 1 归档](archive/2026-12-04_STEP-SIM-006-Step1_D5基准与简并对称红线/INDEX.md) 并登记 [archive/INDEX.md](archive/INDEX.md)；
   - `compileall` 退出码 `0`；`alignment_d5.py` 326 行、`test_alignment_d5.py` 193 行（远低于 1000/1500 行数门禁）；`git diff --check` 通过；未触碰冻结的 `Demo/` 目录；本轮未修改任何业务代码。

### 验证边界

- 本结论仅覆盖 `STEP-SIM-006` Step 2 范围，实测环境为本机 Windows 部署库（企业 `1`，39 件已批准模型）单查询全量精排与自建样件；客户真实 STEP 样本集、P2-a `0.20` 阈值校准与目标部署环境仍待后续阶段验证。

### 下一步提示词（进入 Step 3，发给执行者）

```text
STEP-SIM-006 Step 2 已独立审核通过（APPROVED）。请先按 CRDocs/README.md 归档 Step 2 活动记录，再按 .claude/Plan.md 的 Step 3 实施第 1 档 P1-a（活跃初值批量查询与 Python 侧等价向量化）：
1. 在 Platform/backend/app/geometry_engine/alignment_d5.py 实现：
   - 活跃初值掩码（仅对未触发 _STOP_MM 早停的活跃初值迭代，已收敛初值退出；各初值仍独立执行 90% 截尾）；
   - 活跃初值批量查询（合并前向/反向 closest 及 _fit_rms 查询；全表面 7,728 点精算严格分块在 10,000 点以下，不跨过 libigl 隐式多线程阈值）；
   - 批量 SVD 定秩求解（(N, 576, 6) 调用 np.linalg.svd(full_matrices=False)，按 s > 1e-8 * s_max 定秩，不满秩逐个回退点到点 SVD，严禁改用法方程）；
   - 纯 NumPy 批量 Rodrigues 旋转矩阵与 atan2 双精度 _pose_distance；
2. 跑通 tests/test_alignment_d5.py 及后端单测，用 Step 1 基准脚本对照 Step 1 基线报告做 --baseline 39 件逐件比对，验证判定字段 100% 一致、姿态矩阵与双向 RMS/P95/Max 差值 <= 1e-9（若有截尾边界并列超出，逐例核实来源写入 IMPLEMENTATION.md）；
3. 通过 compileall、行数门禁与 git diff --check 后写入 IMPLEMENTATION.md 并把 STATUS.md 置为 READY_FOR_REVIEW。
```
