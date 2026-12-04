# 当前独立审核记录

## STEP-SIM-006 Step 1 · 第 2 轮独立复审 · 2026-12-04

- **结论**：`APPROVED`（`STEP-SIM-006` Step 1 范围全部闭环，无未解 P0/P1/P2，可进入 Step 2）
- **审核分支与范围**：`apple-ui` 分支，限定 `STEP-SIM-006` Step 1（[benchmark_compare_d5.py](../../../Platform/)backend/scripts/benchmark_compare_d5.py)、[test_alignment_d5.py](../../../Platform/)backend/tests/test_alignment_d5.py) 及本轮 CRDocs 交接）。

### 上轮问题复核结论

- **`SIM006-S1-P1-1`（RESOLVED）**：已将 `--baseline` 读取与完整结构校验前置至 `_run` 之前（`benchmark_compare_d5.py:301-328, 441-445`），改由 `json.loads(path.read_bytes(), parse_constant=_reject_json_constant)` 自动兼容 UTF-8 / UTF-8-BOM / UTF-16LE / UTF-16BE 并拒绝 `NaN`/`Infinity`；新增 `--output` 经同目录临时文件原子写出无 BOM UTF-8 JSON（`benchmark_compare_d5.py:407-421`），并拦截指向 `vault` 内、查询文件本身或非法目录的输出路径。
- **`SIM006-S1-P2-1`（RESOLVED）**：`Platform/backend/tests/test_alignment_d5.py:114` 已补齐 `self.assertIsNone(result["transform_mm"])`，与 `scene_matrix is None` 共同约束简并对称待复核结果。
- **`SIM006-S1-P2-2`（RESOLVED）**：`CRDocs/IMPLEMENTATION.md:18-33` 已更新为 `--output` 与 `Deploy/venv` 直接可运行的 `python -m unittest -v tests.test_alignment_d5`。

### 第 2 轮独立复测证据

1. **按新版复现命令在 Windows PowerShell 5.1 完整复跑（通过）**
   - 仓库根目录 `--output` 生成 39 件基线（`rc1=0`）→ `Platform/backend` 下 `--baseline` + `--output` 复跑（`rc2=0`）→ `unittest -v tests.test_alignment_d5`（`rc3=0`，3/3 通过，耗时 `8.044 s`）。
   - 实测结果：`measured=39`、`errors=0`、`ranking_equal=True`、`changed_candidates=0`（`1e-9` 绝对容差），两份输出均为无 BOM UTF-8（`bom1=False`、`bom2=False`）；两次全量复跑前后核对 `Deploy/vault` 内 180 个文件路径、大小与修改时间，变化数 `vault_diff=0`。
2. **编码兼容、快速失败与输出边界独立探针（通过）**
   - 独立验证 `_load_baseline` 正确读取 UTF-8、UTF-8-BOM、UTF-16LE BOM、UTF-16BE BOM 与 UTF-16 五种编码的 39 件报告；
   - 缺失基线文件与损坏 JSON 在不连库、不进入 `_run` 的情况下立即以退出码 `2` 快速失败；
   - `--output` 指向 `Deploy/vault/illegal_out.json` 被拒绝并返回退出码 `2`，且未写入任何文件。
3. **工程门禁（通过）**
   - `compileall` 退出码 `0`；`benchmark_compare_d5.py` 477 行，`test_alignment_d5.py` 115 行，全库最高 `831` 行（均远低于 1000/1500 上限）；`git diff --check` 通过；未改动冻结的 `Demo/` 目录；本轮未修改任何业务代码。

### 验证边界

- 本结论仅覆盖 `STEP-SIM-006` Step 1 范围，实测环境为本机 Windows 部署库（企业 `1`，39 件已批准模型）单查询全量精排与自建 30° 简并法兰样件；客户真实 STEP 样本集、目标部署环境及 Step 2 实际镜像跳过效果仍待后续步骤与阶段验证。

### 下一步提示词（进入 Step 2，发给执行者）

```text
STEP-SIM-006 Step 1 已独立审核通过（APPROVED）。请先按 CRDocs/README.md 归档 Step 1 活动记录（或在同一话题下进入 Step 2），按 .claude/Plan.md 的 Step 2 实施 P2-a 镜像诊断条件触发：
1. 在 Platform/backend/app/geometry_engine/alignment_d5.py 扩展 _Surface/prepare_surface 的只读不变量字段（缺失不报错，标记不可比较），实现保守跳过判定与简并主轴保护，新增内存返回键 mirror_skip_reason（不写库，保持 mirror_diagnostic 结构不变）；
2. 在 tests/test_alignment_d5.py 补充 3 条回归单测（开壳镜像不跳过、异形闭合件跳过、缺字段不报错不跳过）；
3. 用 Step 1 基准脚本以 Step 1 基线报告做 --baseline 复测，确认 39 件库可靠榜与判定零变化、镜像跳过与单候选耗时显著下降，跑通单测/compileall/行数门禁/git diff --check 后写入 IMPLEMENTATION.md 并将 STATUS.md 置为 READY_FOR_REVIEW。
```

## STEP-SIM-006 Step 1 · 第 1 轮独立审核 · 2026-12-04

- **结论**：`REJECTED`（存在 1 项未解 P1，修复并复核通过后即可进入 Step 2）
- **审核分支与范围**：`apple-ui` 分支，限定 `STEP-SIM-006` Step 1（[benchmark_compare_d5.py](../../../Platform/)backend/scripts/benchmark_compare_d5.py)、[test_alignment_d5.py](../../../Platform/)backend/tests/test_alignment_d5.py) 及本轮 CRDocs 交接）。

### 问题清单

#### P1（阻断本轮通过）

- **`SIM006-S1-P1-1`（OPEN｜Windows PowerShell 5.1 按交接命令复现 `--baseline` 必败，且基线读取校验延后至全量精排之后）**
  - **位置**：`Platform/backend/scripts/benchmark_compare_d5.py:364-375`、`CRDocs/IMPLEMENTATION.md:36-46`
  - **复现与依据**：在 Windows PowerShell 5.1 中严格按 `IMPLEMENTATION.md` 复现命令执行 `... > $baseline`，PowerShell 5.1 重定向默认写入 UTF-16LE（BOM `0xFF 0xFE`）。随后执行 `... --baseline $baseline > $repeat` 时，脚本先执行 `_run(args, source)` 耗时约 120 s 跑完 39 件全量精排，才在第 371 行以固定 `encoding="utf-8-sig"` 读取 `--baseline`，直接抛出 `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xff in position 0: invalid start byte` 并以退出码 `2` 失败。
  - **影响**：本机 Windows 默认环境按交接文档命令无法开箱复现基线比对；同时，基线路径错误、编码不兼容或 JSON 损坏时未在计算前快速失败（fail-fast），会白白消耗整轮 2 分钟精排时间。
  - **整改要求**：
    1. 在 `_run(args, source)` **之前**预读并校验 `--baseline`（文件可读、合法 JSON、基本结构完整），错误时立即以退出码 `2` 退出；
    2. 为脚本增加 `--output <path>` 参数直接写入无 BOM UTF-8 JSON（同时兼容读取 UTF-8 / UTF-8-BOM / UTF-16 BOM 的 `--baseline` 文件），并同步更新 `IMPLEMENTATION.md` 复现命令，消除对 shell 重定向编码的依赖。

#### P2（非阻断建议，可本轮顺手关闭）

- **`SIM006-S1-P2-1`（OPEN｜30° 简并法兰红线单测未显式断言 `transform_mm is None`）**
  - **位置**：`Platform/backend/tests/test_alignment_d5.py:110-114`
  - **说明**：`test_degenerate_c2_flange_withholds_overlay` 已断言 `needs_review`、`review_reason == "SYMMETRY_AMBIGUITY"`、`accepted_poses >= 2`、180° 歧义及 `scene_matrix is None`，但未像同文件 `test_mirror_and_split_surface:51` 那样同时断言 `transform_mm is None`；建议顺手补齐。
- **`SIM006-S1-P2-2`（OPEN｜`IMPLEMENTATION.md` 单测命令未注明 `Deploy/venv` 不含 `pytest`）**
  - **位置**：`CRDocs/IMPLEMENTATION.md:49-50`
  - **说明**：独立实测 `Deploy\venv\Scripts\python.exe -m pytest` 报错 `No module named pytest`；`test_alignment_d5.py` 为标准 `unittest.TestCase`，建议在复现命令中直接给出 `python -m unittest -v tests.test_alignment_d5`，避免读者直接复制 `pytest` 命令失败。

### 独立核对与实测证据

1. **D5 定向单测与 30° 简并法兰核对（通过）**
   - 命令：`Push-Location Platform/backend; ..\..\Deploy\venv\Scripts\python.exe -m unittest -v tests.test_alignment_d5`
   - 结果：3/3 通过（`7.944 s`）。
   - 核对几何构造：`120 × 120 × 10 mm` 方板开两对单面盲孔 `(±30, 0, z=3..10, r=4)` 与 `(0, ±40, z=3..10, r=3)`，满足 $r_x d_x = r_y d_y = 120$，通过 `BRepGProp.VolumeProperties_s` 显式断言 $I_{xx} = I_{yy}$（`rtol=1e-12`）、$|I_{xy}| < 10^{-12} I_{xx}$、$I_{zz} > 1.5 I_{xx}$；两对孔径不等破坏 90° 对称、单面盲孔破坏翻面对称，仅留绕法向 180° $C_2$ 对称；旋转 30° 后经 STEP 写读与生产 `OcctPool` 提取送入 `align_surfaces`，完整断言 `SYMMETRY_AMBIGUITY`、`accepted_poses >= 2`、近 180° 分歧及 `scene_matrix is None`。

2. **39 件基准独立复跑、分段计时与 `1e-9` 对比容差（核心逻辑通过；`--baseline` 编码问题见 `SIM006-S1-P1-1`）**
   - 首次运行（仓库根目录，`enterprise_id=1`，查询件 SHA-256 `db8f47d3765864d47afd5795f19104f25c9740e8cd1171ba0e467f14237a0618`）：退出码 `0`，精排 39 件，可靠榜 3 件（`[38, 29, 30]`），待复核 36 件全为 `ALIGNMENT_FAILED`，错误 0 件。
     - OCCT 冷/热提取：`1.068 s` / `0.205 s`；计算子进程 `spawn` / 导入：`0.198 s` / `0.979 s`（合计 `1.177 s`）；
     - `ranking.json`：`94,965 B`，序列化/写/读/反序列化 `1.51 / 0.22 / 5.77 / 1.52 ms`；粗排 `14.18 ms`；
     - 39 次 `align_surfaces`：`117.28 s`（中位 `3.020 s`，最大 `3.474 s`），其中 `closest` `103.64 s`（88.4%，`55,070` 次调用），`python_residual_s` `13.64 s`（11.6%）；基准总计 `120.38 s`。
   - 二次运行（`Platform/backend` 目录，按原命令 `>` 生成的 UTF-16LE 基线触发 `SIM006-S1-P1-1` 退出码 `2`；将首次报告转为 UTF-8 后复跑 `--baseline`）：退出码 `0`，`comparison = {"absolute_tolerance": 1e-09, "changed_candidates": [], "ranking_equal": true}`；39 次 `align_surfaces` `119.67 s`（中位 `3.070 s`，最大 `3.650 s`，`closest` 88.3% / 其余 11.7%，总计 `122.74 s`）。
   - 比较器与错误分支独立探针：同报告一致、`+5e-10` 距离扰动通过、`+2e-9` 距离扰动与 `+2e-9` `scene_matrix` 扰动均准确检出、`candidate_sha256` 篡改被拒绝、无效 `--model-id 999999` 返回退出码 `2`。

3. **特征与 NPZ 版本匹配及只读边界（通过）**
   - `_snapshot_inputs` 在 PostgreSQL 事务内显式设置 `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY`（独立探针实测 `transaction_read_only=on`、`transaction_isolation=repeatable read`）；
   - 经 `active_rule_snapshot` 与 `load_ready_features` 锁定同一 `feature_version`（`1.0.0`），校验 `Model.status == "APPROVED"`、`ModelFeature.status == "READY"` 与 `feature_payload["feature_version"]` 一致，且 `vault_path` 防越界并校验 `.npz` 文件存在；查询件使用同版本提取；
   - 计算子进程 `_compute` 清除 `STEP_PLATFORM_DATABASE_URL`；临时产物均落入系统临时目录且未生成 GLB；两次复跑前后核对 `Deploy/vault` 内 180 个文件路径、大小与修改时间，变化数为 `0`。

4. **P2-a 预计可省 32/38 次的分母与简并保护口径（通过）**
   - 实测 39 件均满足 `comparable=True`；实际执行镜像诊断 `38` 次（可靠榜 `id=38` 因 `rms=0.0000 < mirror_margin_mm=0.05` 未跑镜像；可靠榜 `id=29/30` 虽跑了镜像但 `accepted_poses=1`，按规则不进入 `eligible`）；
   - 36 件 `ALIGNMENT_FAILED` 中 32 件计入 `estimated_avoidable`：占 39 件全量 `82.1%`（`fraction_of_measured_pairs`），占 38 次实际镜像诊断 `84.2%`（`fraction_of_actual_mirror_runs`），占 36 件右手系失败候选 `88.9%`；分母定义清晰准确；
   - 简并保护（任一方 OBB 相邻边相对差 `<= 0.20` 时仅比对体积与面积）：实测触发 `7` 件（`id=8, 15, 16, 22, 23, 24, 25`），其中 `id=22` 因体积和面积均在 `0.20` 内而保守保留镜像诊断，其余 6 件仍因体积/面积超限计入可省。

5. **工程门禁（通过）**
   - `compileall` 退出码 `0`；`Platform/` 88 个手写源文件最高 `831` 行（`< 1000` 预警线，`benchmark_compare_d5.py` 383 行，`test_alignment_d5.py` 114 行）；`git diff --check` 通过；未改动冻结的 `Demo/` 目录。

### 验证边界

- 本轮仅验证本机 Windows 部署库（企业 `1`，39 件已批准模型）的单查询全量精排及自建 30° 简并法兰样件；客户真实 STEP 样本、目标部署环境及 Step 2 实际镜像跳过率仍待后续阶段实测。
- 本轮未修改任何业务代码。

### 下一轮提示词（给执行者）

```text
读取 CRDocs/STATUS.md、CRDocs/REVIEW.md 与 CRDocs/IMPLEMENTATION.md，仅在 STEP-SIM-006 Step 1 范围内修复 SIM006-S1-P1-1（以及顺手处理 P2-1/P2-2）：
1. 在 benchmark_compare_d5.py 中将 --baseline 读取与格式校验前置到 _run 之前实现快速失败，新增 --output 直接写 UTF-8 JSON，并兼容读取 UTF-8 / UTF-8-BOM / UTF-16 基线文件；
2. 在 test_alignment_d5.py 的 30° 简并法兰单测补齐 transform_mm is None 断言；
3. 更新 IMPLEMENTATION.md 的复现命令（使用 --output 与 unittest），按规则自测并把 STATUS.md 置回 READY_FOR_REVIEW。
```
