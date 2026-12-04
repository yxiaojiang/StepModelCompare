# 当前执行交接记录

## STEP-SIM-006 Step 1 · 第 2 轮整改交接 · 2026-12-04

分支 `apple-ui`。[第 1 轮独立审核记录](REVIEW.md)

### 整改内容

- `SIM006-S1-P1-1` 在 [基准脚本](../../../Platform/)backend/scripts/benchmark_compare_d5.py) 中先读取 `--baseline` 的原始字节并解析 JSON，接受 UTF-8、UTF-8 BOM 和 UTF-16 BOM。报告版本、输入快照、逐件判定及距离与矩阵、候选完整性和榜单结构均在调用 `_run` 之前校验。路径、编码或结构错误返回退出码 `2`。有效报告仍在精排后核对本次输入指纹及 `1e-9` 容差。
- `SIM006-S1-P1-1` 新增 `--output`，在目标目录中写出无 BOM 的 UTF-8 JSON 并原子替换目标文件。省略参数时继续写标准输出。输出路径须指向现有目录中的文件，位于模型库之外且与查询 STEP 不同。
- `SIM006-S1-P2-1` 在 [30° 简并法兰单测](../../../Platform/)backend/tests/test_alignment_d5.py) 加入 `transform_mm is None`，与 `scene_matrix is None` 共同约束待复核结果。
- `SIM006-S1-P2-2` 复现命令改用 `--output` 和 Python 自带的 `unittest`，可直接使用 `Deploy/venv`。

### 复现命令

先在当前 PowerShell 会话配置 `STEP_PLATFORM_DATABASE_URL`，使用可读取本机部署库的连接。以下命令从仓库根目录开始，沿用本机样本。

```powershell
$query = (Resolve-Path 'Deploy/vault/queries/enterprise-1/0b967b0d2e544c45838eb54e9194b492.step').Path
$baseline = Join-Path $env:TEMP 'step-sim-006-d5-r2-baseline-39.json'
$repeat = Join-Path $env:TEMP 'step-sim-006-d5-r2-repeat-39.json'
& .\Deploy\venv\Scripts\python.exe Platform/backend/scripts/benchmark_compare_d5.py --query-step $query --enterprise-id 1 --output $baseline
if ($LASTEXITCODE -ne 0) { throw "基准生成失败，退出码 $LASTEXITCODE" }
Push-Location Platform/backend
try {
    & ..\..\Deploy\venv\Scripts\python.exe scripts/benchmark_compare_d5.py --query-step $query --enterprise-id 1 --baseline $baseline --output $repeat
    if ($LASTEXITCODE -ne 0) { throw "基准对照失败，退出码 $LASTEXITCODE" }
    & ..\..\Deploy\venv\Scripts\python.exe -m unittest -v tests.test_alignment_d5
    if ($LASTEXITCODE -ne 0) { throw "D5 定向测试失败，退出码 $LASTEXITCODE" }
} finally {
    Pop-Location
}
```

### 自测证据与边界

- Windows PowerShell `5.1.19041.6456` 实机将第 1 轮报告重定向为带 BOM 的 UTF-16LE，以该文件运行 `--baseline` 并用 `--output` 直写。39 件全部完成，错误 0，`changed_candidates=[]`、`ranking_equal=true`，退出码 `0`，输出确认为无 BOM 的 UTF-8。另以模型 `38` 验证从仓库根目录生成 UTF-8 基线，再从 `Platform/backend` 读取该基线并写出复跑报告。
- CLI 隔离探针以第 1 轮 39 件真实报告为载荷并替换 `_run`，验证 UTF-8、UTF-8 BOM、带 BOM 的 UTF-16LE/BE，验证无 BOM 输出和标准输出兼容性。11 种错误输入均返回 `2`，且 `_run` 调用次数为 0。模拟文件替换失败时，原报告完整且无临时输出残留。实机 CLI 拒绝 `Deploy/vault` 内的报告路径。
- 从 `Platform/backend` 运行 `..\..\Deploy\venv\Scripts\python.exe -m unittest -v tests.test_alignment_d5`，3 项通过（11.38 秒），包含两套矩阵均为空的 30° 简并法兰断言。
- `Deploy/venv` 执行 `python -m compileall -q Platform/backend/app Platform/backend/scripts Platform/backend/tests`，以及 `git diff --check` 与基准脚本新文件空白检查，均通过。扫描 `Platform/` 88 个手写源文件，最高 831 行，基准脚本 477 行，D5 测试 115 行。
- 验证范围为 Windows 开发机、部署库和自建法兰样件。客户 STEP 样本集与目标部署环境仍待验收。

## STEP-SIM-006 Step 1 · 第 1 轮 · 2026-12-04

分支 `apple-ui`。实施依据见 [Step 1](../../../.claude/)Plan.md) 和 [STEP-SIM-006 采纳决定](../../../PlanDocs/)DECISIONS.md)。

### 实施内容

- [benchmark_compare_d5.py](../../../Platform/)backend/scripts/benchmark_compare_d5.py) 从指定企业的 `APPROVED` 模型读取当前版本的 `d6_obb`、`d2_volume`、`d4_surface`、`topology` 及同版本网格。使用 PostgreSQL `REPEATABLE READ READ ONLY` 读取生效规则、版本和候选。查询特征由 `OcctPool` 从 STEP 提取，`ranking.json`、查询 NPZ 和子进程报告均使用系统临时目录。
- 重用 `rank_candidates`、`prepare_surface` 和 `align_surfaces`。榜单名额、任务预算及规则预算由本次候选数决定，以覆盖库内每个候选。使用 `rank_candidates` 的首个进度回调隔离粗排时间，在独立计算子进程内计时 `closest` 并观察镜像诊断调用。`python_residual_s` 是 `align_surfaces` 总耗时减去 `closest`，含 NumPy/SciPy 等其余工作。
- JSON 报告提供按模型 ID 排序的门禁、合格姿态数、歧义对数、双向 RMS/P95/Max、毫米制和场景变换矩阵，以及镜像诊断。`--baseline` 核对查询件、候选特征与缓存、版本和规则指纹，再逐件对照门禁字段、双向距离和矩阵，距离与矩阵的绝对容差为 `1e-9`。判定或榜单有变化时退出码为 `1`。
- P2-a 估算要求双方闭合且体积、总面积和 OBB 三边均为有限正数、右手系无合格姿态且现行算法实际执行了镜像诊断。相对差使用 `max(a,b)` 为分母，阈值为 `0.20`。当任一方 OBB 相邻边相对差 `<= 0.20` 时，估算只使用体积和面积。相邻边判定是此次估算口径，Step 2 仍需校准。
- [test_alignment_d5.py](../../../Platform/)backend/tests/test_alignment_d5.py) 用 OCCT 构造 `120 × 120 × 10 mm` 方形法兰。两对同深、不同半径盲孔以 `半径 × 偏心距` 相等保持 `Ixx ≈ Iyy`，保留绕法向 180° 对称。把另一个姿态绕法向旋转 30°，两件均经 STEP 写读和生产特征提取送入 D5。测试要求 `SYMMETRY_AMBIGUITY`、至少两个合格姿态、存在接近 180° 的分歧且 `scene_matrix is None`。

### Windows 本机基线

`Deploy/venv` Python 3.13.14，企业 `1`，特征 `1.0.0`，生效规则 ID `1`。查询件 `0b967b0d2e544c45838eb54e9194b492.step` 取自 `Deploy/vault/queries/enterprise-1`，SHA-256 为 `db8f47d3765864d47afd5795f19104f25c9740e8cd1171ba0e467f14237a0618`。真实 PostgreSQL 中已批准、就绪的特征及对应 NPZ 均为 39 件。可靠榜 3 件，待复核 36 件均为 `ALIGNMENT_FAILED`，输入或几何错误 0 件。

| 分段 | 仓库根目录运行 | `Platform/backend` 复跑 |
| --- | ---: | ---: |
| OCCT 冷启动及查询提取 / 常驻进程查询提取 | 1.066 / 0.211 s | 1.030 / 0.207 s |
| Windows 计算进程 `spawn` / 数值与评分依赖导入 | 0.186 / 1.222 s | 0.187 / 0.953 s |
| `ranking.json` 大小 | 94,965 B | 94,965 B |
| JSON 序列化 / 写入 / 读取 / 反序列化 | 1.51 / 0.23 / 6.55 / 1.58 ms | 1.50 / 0.23 / 6.57 / 1.67 ms |
| 粗排 | 13.09 ms | 12.58 ms |
| 39 次 `align_surfaces` 总计 / 中位数 / 最大值 | 127.41 / 3.192 / 4.253 s | 123.97 / 3.121 / 4.157 s |
| `closest` / 其余 `align_surfaces` 耗时 | 112.15 s（88.0%）/ 15.26 s（12.0%） | 109.35 s（88.2%）/ 14.62 s（11.8%） |
| 基准总耗时 | 130.87 s | 126.89 s |

两轮各执行镜像诊断 38 次，P2-a 预计可省 32 次，占 39 个完整候选对的 **82.1%**，占 38 次实际镜像诊断的 **84.2%**。这两项比例来自同一个查询件。现行版本实际跳过 0 次。

### 第 1 轮验收证据

第 1 轮的 PowerShell 重定向命令及复现问题见 [独立审核记录](REVIEW.md)。当前复现命令见本文件第 2 轮。

- `python -m pytest -q tests/test_alignment_d5.py` 使用 `Deploy/venv` 从 `Platform/backend` 运行，3 项通过（9.11 s）。
- `python -m pytest -q` 从 `Platform/backend` 运行，53 通过、26 跳过、18 个子测试通过，1 条 FastAPI/Starlette `httpx` 弃用警告。本次未设置 `STEP_PLATFORM_TEST_POSTGRES_URL`。pytest 与 HTTP 测试依赖从系统临时目录加载。
- `python -m compileall -q Platform/backend/app Platform/backend/scripts Platform/backend/tests` 通过。检查 `Platform/` 88 个手写源文件，最高 831 行，基准脚本 383 行，D5 测试 114 行。`git diff --check` 及新文件空白检查通过。
- 只读事务探针返回 `transaction_read_only=on`、`transaction_isolation=repeatable read`。无效候选 ID 和 1 秒计算超时均返回退出码 `2`。以实际报告复查比较器，同报告和阈值内扰动一致，超阈值扰动检出，输入指纹变化被拒绝。
- 两次完整运行均精排 39 件，`--baseline` 返回 `changed_candidates=[]`、`ranking_equal=true`，退出码为 `0`。复跑前后核对 vault 内 180 个文件的路径、大小及修改时间，变化数为 0。

### 实测边界

本轮证据覆盖本机 Windows 部署库的单查询全量精排与自建法兰测试。基准总耗时包含冷、热两次 OCCT 查询提取，查询未导出 GLB。客户 STEP 样本集、目标部署环境、HTTP 排队与同步返回时限继续单独验收。P2-a 镜像跳过率当前为预测值，Step 2 实施后再复测。
