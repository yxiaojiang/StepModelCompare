# 当前执行交接记录

## STEP-SIM-006 Step 2 · 第 1 轮 · 2026-12-04

分支 `apple-ui`。实施依据见 [当前计划](../.claude/Plan.md) 和 [Step 1 独立审核归档](archive/2026-12-04_STEP-SIM-006-Step1_D5基准与简并对称红线/INDEX.md)。

### 实施内容

- [alignment_d5.py](../Platform/backend/app/geometry_engine/alignment_d5.py) 在冻结的 `_Surface` 上保存体积、总面积和三条 OBB 边长的只读元组。只有闭合、体积可用且值齐全、有限、为正时才可比较。缺项和非法值视为不可比较，旧载荷仍按原路径配准。
- 保留原镜像进入条件。原本会进入镜像分支的候选只有在无合格右手姿态、无对称歧义且双方可比较时，才允许按不变量相对差跳过。以较大值为分母，相对差须严格大于 `0.20`。任一方 OBB 相邻边相对差不超过 `0.20` 时，仅用体积与面积判定，以免简并主轴转动导致误跳。
- 跳过时维持 `ALIGNMENT_FAILED` 与空变换，`mirror_diagnostic` 仍为 `None`，新增内存诊断 `mirror_skip_reason = "INVARIANT_MISMATCH"`，其余路径返回 `None`。核对 [trial_job.py](../Platform/backend/app/compare/trial_job.py) 的持久化映射，该键不入库。
- [test_alignment_d5.py](../Platform/backend/tests/test_alignment_d5.py) 增加开壳镜像、闭合异形、缺不变量三条回归。闭合异形用实际调用记录验证左手系 ICP 未运行，另用子测试覆盖简并 OBB 保护。原拆分表面、手性和 $C_2$ 安全红线继续复测。

### 39 件基准复测

本机 Windows，使用 `Deploy/venv` 以及 Step 1 第 2 轮独立审核生成的 `step-sim-006-audit-r2-baseline-39.json`。沿用企业 `1`、特征 `1.0.0` 与同一个 STEP 查询件、规则和候选指纹。

| 指标 | Step 1 | Step 2 | 变化 |
| --- | ---: | ---: | ---: |
| 镜像诊断执行 / 跳过 | 38 / 0 | 6 / 32 | 执行次数下降 84.2% |
| 39 件的单候选精排中位数 | 3.029 s | 1.589 s | 下降 47.5% |
| 实际跳过的 32 件精排中位数 | 3.015 s | 1.547 s | 下降 48.7% |
| 39 次 D5 精排总耗时 | 118.279 s | 72.498 s | 下降 38.7% |
| 含冷、热 OCCT 提取的基准总耗时 | 121.323 s | 75.470 s | 下降 37.8% |
| AABB 最近点查询次数 | 55,070 | 32,106 | 减少 22,964 次 |

`--baseline` 退出码 `0`，`changed_candidates=[]`、`ranking_equal=true`。复核报告原始数值，39 件判定、合格姿态数、歧义数、双向距离、变换矩阵与 `mirror_diagnostic` 均完全相同。可靠榜仍为 `[38, 29, 30]`，待复核 36 件均为 `ALIGNMENT_FAILED`，错误 0 件。32 个实际跳过的模型 ID 与 Step 1 预计跳过集合完全相同，占 39 个候选对的 82.1%。

### 复现与工程门禁

先在 PowerShell 会话配置本地只读访问所需的 `STEP_PLATFORM_DATABASE_URL`，并准备归档所述 Step 1 全量基线。以下命令从 `Platform/backend` 运行。

```powershell
$query = (Resolve-Path '../../Deploy/vault/queries/enterprise-1/0b967b0d2e544c45838eb54e9194b492.step').Path
$baseline = Join-Path $env:TEMP 'step-sim-006-audit-r2-baseline-39.json'
$output = Join-Path $env:TEMP 'step-sim-006-step2-compare-39.json'
& ..\..\Deploy\venv\Scripts\python.exe scripts/benchmark_compare_d5.py --query-step $query --enterprise-id 1 --baseline $baseline --output $output
& ..\..\Deploy\venv\Scripts\python.exe -m unittest -v tests.test_alignment_d5
```

- D5 定向单测 6 项通过（10.04 秒）。临时 STEP 探针使用 Demo 的 `DEV-BASE.step`、姿态和单位重新导出的 `DEV-POSE-INCH.step`，及在临时目录生成的 `DEV-BASE` 镜像。重导出件进入可靠结果，镜像件仍为 `HANDEDNESS_MISMATCH`，两组均未触发不变量跳过。
- 后端 `python -m pytest -q` 使用临时测试依赖，56 项通过、26 项跳过、20 个子测试通过，1 条 FastAPI/Starlette `httpx` 弃用警告。本次未设置 `STEP_PLATFORM_TEST_POSTGRES_URL`。
- 仓库根目录执行 `python -m compileall -q Platform/backend/app Platform/backend/scripts Platform/backend/tests` 与 `git diff --check` 均通过。扫描 `Platform/` 88 个手写源文件，最大 831 行，精排模块 326 行，D5 测试 193 行。

### 验证边界

提速为本机单查询全量精排的对比证据。客户 STEP 样本、高复杂度模型和目标部署环境仍待验收。对不同样本，阈值可能影响待复核原因细分，尤其是镜像标签，相关比例需用客户样本再测。
