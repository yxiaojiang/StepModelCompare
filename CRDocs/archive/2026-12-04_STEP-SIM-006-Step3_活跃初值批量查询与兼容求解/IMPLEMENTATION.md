# 当前执行交接记录

## STEP-SIM-006 Step 3 · 第 1 轮 · 2026-12-04

分支 `apple-ui`。Step 2 已独立审核通过，状态、审核原文、实施记录及延期项快照已归档。实施范围按当前计划，最近面法向并列的兼容求解已获用户授权。[Step 2 归档](archive/2026-12-04_STEP-SIM-006-Step2_闭合体镜像诊断条件触发/INDEX.md) · [当前计划](../.claude/Plan.md)

### 实施内容

- D5 对每个初值分别保留前向和反向各 90% 截尾，写回本轮姿态后按 `_STOP_MM` 更新活跃掩码。每轮活跃初值的两个方向各调用一次 `closest`，结束后合并所有初值的拟合 RMS 查询。全表面双向精算按采样次序分块，每次最多 9,999 点。[D5 实现](../Platform/backend/app/geometry_engine/alignment_d5.py) · [libigl AABB 源码](https://github.com/libigl/libigl/blob/v2.6.0/include/igl/AABB.cpp#L1203-L1219)
- 普通初值堆叠 `(N, 576, 6)` 雅可比执行 `np.linalg.svd(full_matrices=False)`，按 `s > 1e-8 * s_max` 定秩。满秩直接由 SVD 因子求解，秩不足逐个回退点到点 SVD。旋转用纯 NumPy 半角展开的 Rodrigues 公式，姿态角用双精度 `atan2`，由相对旋转矩阵的反对称部分和迹取值。[D5 求解](../Platform/backend/app/geometry_engine/alignment_d5.py#L293)
- 兼容路径检测截尾保留点落在三角形边或顶点，以及第 90% 截尾距离的数值并列。首轮命中的初值直接沿用旧版 `lstsq(rcond=1e-8)` 和 `Rotation.from_rotvec` 的浮点运算。后续才命中的初值从原始姿态重算一次。两条路径均使用批量 AABB 查询和各初值独立早停。[兼容求解](../Platform/backend/app/geometry_engine/alignment_d5.py#L341)
- 新增定向覆盖活跃掩码、批量查询与全量分块、兼容路径从原初值重算、混合秩回退，以及零角、`0.05°` 和接近 `180°` 的姿态角精度。[D5 测试](../Platform/backend/tests/test_alignment_d5.py)

### 39 件 Step 1 基线对照

本机 Windows 部署，企业 `1`，特征版本 `1.0.0`，`Deploy/venv`，`OPENBLAS_NUM_THREADS=1`。与 Step 1 第 2 轮独立审核基线的查询、候选和规则指纹相同。

- 基准退出码 `0`，`changed_candidates=[]`，`ranking_equal=true`，测量 39 件、错误 0 件。`needs_review`、`review_reason`、`unique_poses`、`accepted_poses` 和 `disagreement_count` 39/39 一致。可靠榜为 `[38, 29, 30]`，36 件待复核顺序和 `ALIGNMENT_FAILED` 原因一致。
- 3 件发布姿态的 `transform_mm` 和 `scene_matrix`，以及 39 件双向 RMS、P95、Max 和镜像诊断，相对基线的最大绝对差均为 `0`，通过 `1e-9` 门槛。Step 2 的镜像诊断仍执行 6 次、跳过 32 次。
- AABB `closest` 调用由 Step 2 独立审核的 `32,106` 次降至 `1,444` 次，下降 `95.5%`。本轮精排总耗时 71.791 秒，Step 2 独立实测为 74.372 秒。本轮数值验收与回归测试有重叠，精排耗时对照由 Step 4 在独立运行中裁决。
- 对同一批输入重查首轮对应点。936 个右手初值与 144 个镜像初值全部命中保守兼容路径，批量 SVD 在混合秩单测中单独验证。本次 39 件实测覆盖批量 AABB 与兼容求解，批量 SVD 的实际覆盖率和提速需要其他样本验证。

### 对称及镜像样例

用归档前留存的 Step 2 模块与当前模块，对同一对 AABB 和网格调用 `align_surfaces`。拆分同表面、闭合镜像、开壳镜像、Demo 对称件及 30° 简并 `C2` 法兰的五项判定字段全一致，双向距离、镜像诊断与可发布矩阵的最大绝对差均为 `0`。闭合与开壳镜像均为 `HANDEDNESS_MISMATCH`，两个对称样例均为 `SYMMETRY_AMBIGUITY`。简并法兰保留 2 个合格姿态和 1 条歧义。

### 兼容路径加入前的逐件溯源

纯批量 SVD 版本的 39 件判定全部一致，33 件精算距离超差。使用相同网格按初值追踪旧、新最终入选的 45 条轨迹。当同一初值的前后两条轨迹首次出现大于 `1e-9` 的姿态矩阵逐元素差值时，输入姿态最大差至多 `1.81e-12`，前后向各自保留的截尾样本集合相同。表中计数为当时返回同一最近点和同一平方距离、但三角面法向发生变化的保留样本数。用重心坐标检测潜在面边界后，重验 39 件无超差。

| 模型 ID | 旧初值 → 批量初值 | 初值 / 首次分叉轮次 / 同点异法向数 | 最大距离统计差（mm） |
| --- | --- | --- | ---: |
| 1 | 19 → 19 | 19 / 2 / 3 | 0.237091973 |
| 2 | 7 → 7 | 7 / 2 / 5 | 0.0592989392 |
| 3 | 3 → 3 | 3 / 2 / 1 | 0.00145591597 |
| 4 | 7 → 7 | 7 / 2 / 4 | 0.0511387639 |
| 5 | 4 → 4 | 4 / 2 / 2 | 0.11342213 |
| 6 | 3 → 3 | 3 / 3 / 2 | 0.0163151247 |
| 7 | 1 → 7 | 1 / 2 / 1；7 / 2 / 3 | 4.04154434 |
| 8 | 6 → 6 | 6 / 2 / 2 | 0.0932408478 |
| 9 | 7 → 3 | 3 / 3 / 1；7 / 3 / 3 | 0.377133702 |
| 10 | 7 → 3 | 3 / 2 / 2；7 / 2 / 4 | 0.0535225537 |
| 11 | 4 → 4 | 4 / 2 / 3 | 0.159130184 |
| 12 | 0 → 0 | 0 / 2 / 2 | 0.00161144908 |
| 13 | 3 → 3 | 3 / 2 / 2 | 0.071146894 |
| 14 | 2 → 16 | 2 / 3 / 2；16 / 2 / 1 | 0.303431009 |
| 15 | 0 → 0 | 0 / 3 / 2 | 0.0373136084 |
| 16 | 4 → 4 | 4 / 2 / 1 | 0.0807285967 |
| 17 | 20 → 20 | 20 / 8 / 1 | 0.0101116584 |
| 18 | 0 → 0 | 0 / 2 / 1 | 0.00194392848 |
| 19 | 5 → 4 | 4 / 2 / 1；5 / 2 / 2 | 0.611075175 |
| 20 | 4 → 4 | 4 / 2 / 1 | 0.0327224775 |
| 21 | 7 → 0 | 0 / 11 / 1；7 / 2 / 2 | 3.87447275 |
| 22 | 23 → 23 | 23 / 3 / 1 | 0.143189004 |
| 23 | 4 → 3 | 3 / 2 / 1；4 / 2 / 3 | 1.28791626 |
| 24 | 0 → 0 | 0 / 3 / 2 | 0.0778133816 |
| 25 | 1 → 22 | 1 / 3 / 3；22 / 3 / 2 | 7.18405295 |
| 28 | 5 → 8 | 5 / 3 / 2；8 / 2 / 1 | 1.17594217 |
| 32 | 4 → 20 | 4 / 3 / 2；20 / 5 / 2 | 0.0912159874 |
| 33 | 5 → 5 | 5 / 3 / 1 | 0.00324789764 |
| 34 | 0 → 0 | 0 / 2 / 2 | 0.0725105232 |
| 35 | 6 → 6 | 6 / 3 / 5 | 2.955891 |
| 36 | 4 → 0 | 0 / 3 / 1；4 / 2 / 1 | 0.298307015 |
| 37 | 7 → 7 | 7 / 2 / 4 | 0.24934202 |
| 39 | 5 → 4 | 4 / 2 / 13；5 / 2 / 16 | 3.31057916 |

初值编号从 0 开始，迭代轮次从 1 开始。模型 25 差异最大，位于候选至查询方向的 Max，差 `7.184052948624284 mm`。纯批量版的简并法兰也曾改变歧义结果，加入兼容路径后的同件判定和双向统计均与 Step 2 一致。

### 复现与工程门禁

先在 PowerShell 会话设置本机数据库连接 `STEP_PLATFORM_DATABASE_URL`。基准脚本使用只读事务，报告和中间产物使用临时目录。以下命令从 `Platform/backend` 运行。

~~~powershell
$env:OPENBLAS_NUM_THREADS = '1'
$query = (Resolve-Path '../../Deploy/vault/queries/enterprise-1/0b967b0d2e544c45838eb54e9194b492.step').Path
$vault = (Resolve-Path '../../Deploy/vault').Path
$baseline = Join-Path $env:TEMP 'step-sim-006-audit-r2-baseline-39.json'
$output = Join-Path $env:TEMP 'step-sim-006-step3-final-39.json'
& ..\..\Deploy\venv\Scripts\python.exe scripts/benchmark_compare_d5.py --query-step $query --enterprise-id 1 --vault $vault --baseline $baseline --output $output
& ..\..\Deploy\venv\Scripts\python.exe -m unittest -v tests.test_alignment_d5
& ..\..\Deploy\venv\Scripts\python.exe -m pytest -q
~~~

- D5 定向单测 10 项通过（11.357 秒）。
- 后端 pytest 86 项、32 个子测试通过（150.95 秒），1 条 Starlette/httpx 弃用警告。测试专用 PostgreSQL 18 实例监听回环地址，由 `STEP_PLATFORM_TEST_POSTGRES_URL` 指向测试库；测试结束后停止实例。
- 仓库根目录执行 `Deploy/venv/Scripts/python.exe -m compileall -q Platform/backend/app Platform/backend/scripts Platform/backend/tests` 与 `git diff --check` 均通过。扫描 `Platform/` 88 个手写源文件，最大 831 行，`alignment_d5.py` 462 行，`test_alignment_d5.py` 302 行。
- 初次兼容路径复测报告为 `%TEMP%/step-sim-006-step3-compat-39.json`，样例对照为 `%TEMP%/step-sim-006-step3-compat-samples.json`，初次纯批量路径逐件轨迹为 `%TEMP%/step-sim-006-step3-trace.jsonl`。

### 验证边界

结论覆盖本机 Windows 部署库的单查询全量精排、仓库自建样件和本机 PostgreSQL 测试实例。客户 STEP 样本、目标部署环境、其他样本的兼容路径覆盖率和全链路提速归入后续实测。
