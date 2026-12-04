# 当前执行交接记录

## STEP-SIM-006 Step 4 · 第 1 轮 · 2026-12-04

分支 `apple-ui`。Step 3 第 1 轮独立审核为 `APPROVED`，状态、审核原文、实施及延期项快照已完整归档，原件与归档的 SHA-256 一致。本轮执行 Step 4 的复测和裁决。[Step 3 归档](archive/2026-12-04_STEP-SIM-006-Step3_活跃初值批量查询与兼容求解/INDEX.md) · [当前计划](../.claude/Plan.md) · [STEP-SIM-006 已采纳决定](../PlanDocs/DECISIONS.md#step-sim-0062026-12-03对比任务精排性能与大库扩展d5-配准提速镜像诊断条件触发与剪枝下限)

### 空载与样本控制

- 本机 Windows 10 19045、Intel Core i7-9750H（6 物理核 / 12 逻辑处理器），全程使用同一 `Deploy/venv` 和 `OPENBLAS_NUM_THREADS=1`。三个版本使用同一 Step 1 基准脚本，依次独立运行。Step 1 的 D5 模块取自 `140d064`，Step 2 取自 Step 3 实施前留存副本，Step 3 使用当前已审核源码。两个旧模块只替换在临时后端副本。测试和 HTTP 探针在基准结束后执行。
- 启动前 5 秒采样中，单一后台进程最大累积 CPU 为 `0.31 s`。运行中每 4 秒采样进程 CPU，共 31 / 19 / 18 个窗口。从每窗口前 10 名剔除基准 Python 后，其他进程合计中位为 0.264 / 0.331 / 0.347 个逻辑核，合计峰值为 0.854 / 1.023 / 0.624，单一进程峰值为 0.452 / 0.482 / 0.346。窗口内前 10 名只有一个 Python 计算进程。后续只读查询确认原部署库当时的排队或运行中对比任务、索引中任务均为 0。
- 企业 `1`，特征版本 `1.0.0`，规则 ID `1`。沿用独立审核的同一个查询、39 个候选及规则指纹，这批候选有 35 件为 608 个网格三角面，其余为 456 面两件、592 面及 606 面各一件。基准使用 PostgreSQL 只读事务，原部署卷 180 个文件前后 SHA-256 和文件清单均一致。
- 三个版本的 `--baseline` 均返回 `0`、`changed_candidates=[]`、`ranking_equal=true`。39 件候选的五项判定字段、双向 RMS/P95/Max、两种姿态矩阵和镜像诊断，与 Step 1 第 2 轮独立审核基线逐值相同。可靠榜仍为 `[38, 29, 30]`，其余 36 件为 `ALIGNMENT_FAILED`，0 件计算错误。基准脚本将 `top_n` 和预算设为 39，保证逐件做精排。

### Step 1 → Step 2 → Step 3 分段实测

以下是本轮同机串行实测，耗时单位为秒。各候选精排时间使用 `align_surfaces`，候选 NPZ/AABB 准备单计。Python 侧余量为精排总耗时扣除最近点查询计时后之差，包含 NumPy、SciPy 及其他调度逻辑。

| 分段或计数 | Step 1 原实现 | Step 2 + P2-a | Step 3 + P1-a |
| --- | ---: | ---: | ---: |
| 单候选精排中位 | 3.179 | 1.649 | 1.579 |
| 单候选精排最大 | 3.696（模型 39） | 3.861（模型 30） | 3.725（模型 30） |
| 相同 32 个可跳过件精排中位 | 3.155 | 1.608 | 1.562 |
| 相同 32 个可跳过件精排最大 | 3.696 | 2.132 | 1.902 |
| 39 件精排总计 | 122.345 | 75.831 | 71.951 |
| 其中 AABB `closest` 用时 | 107.270（87.68%） | 66.612（87.84%） | 65.237（90.67%） |
| Python 侧余量 | 15.075（12.32%） | 9.218（12.16%） | 6.714（9.33%） |
| `closest` 调用数 | 55,070 | 32,106 | 1,444 |
| 镜像执行 / 跳过 | 38 / 0 | 6 / 32 | 6 / 32 |
| 镜像跳过占全部候选 | 0.0% | 82.1% | 82.1% |
| 数据库快照及路径 | 0.486 | 0.370 | 0.336 |
| OCCT 冷提取 / 热提取 | 1.102 / 0.209 | 1.162 / 0.220 | 1.129 / 0.229 |
| 排序输入序列化 / 写盘 | 0.0017 / 0.0002 | 0.0024 / 0.0003 | 0.0026 / 0.0004 |
| 计算子进程 spawn / 导入 | 0.196 / 1.056 | 0.208 / 1.055 | 0.206 / 1.073 |
| 子进程读取 / 反序列化 | 0.0067 / 0.0015 | 0.0066 / 0.0016 | 0.0063 / 0.0019 |
| 查询网格及 AABB | 0.0098 | 0.0106 | 0.0117 |
| 粗排 | 0.0156 | 0.0136 | 0.0132 |
| 39 件候选 NPZ 与 AABB 准备总计 | 0.0771 | 0.0794 | 0.0866 |
| 子进程内部排序总计 | 122.443 | 75.928 | 72.055 |
| 计算子进程往返 | 123.825 | 77.310 | 73.451 |
| 基准总耗时（含冷、热两次 OCCT） | 125.630 | 79.070 | 75.153 |

- P2-a 省去原先 38 次镜像诊断中的 32 次（84.2%），总精排下降 38.0%。P1-a 在此基础上再减少 95.5% 的 AABB 调用，Python 侧余量下降 27.2%，总精排下降 5.1%，单候选精排中位再省 0.070 秒。两阶段合计使基准总耗时下降 40.2%。本样本剩余 90.7% 的精排耗时在 AABB 最近点查询。
- Step 1、Step 2 采用旧式逐初值求解。Step 3 在同输入复查实际 45 组方向（39 右手、6 镜像）的首轮对应点，右手 936/936、镜像 144/144 均命中兼容路径。共 1,079 个命中三角面边界，1 个仅命中截尾距离并列。此数据的批量 SVD 命中为 0，P1-a 的实测收益来自批量查询与 Python 侧变化，批量 SVD 的实际库覆盖率仍需其他样本。

### 25 秒混合同步与跑满 K

使用独立本机 PostgreSQL 18、新迁移测试库、临时模型卷和回环 Uvicorn HTTP，启用实际 ASGI 生命周期、队列、OCCT、任务级计算和发布事务。配置 `sync_wait_timeout=25 s`、`compare_job_timeout=300 s`、`queue_wait_timeout=60 s`、`reaper_ttl=391 s`、`K=50`。源特征、NPZ 和 GLB 从部署库只读复制，测试用模型及账号仅存在于隔离库。初次夹具探针识别到缺 GLB 引用会使特征行无法就绪，补齐真实引用并核对全部特征就绪后重新测量。计时从客户端 POST 前起算，严格按响应的 `Retry-After=1` 轮询。

| 场景 | 精排 / 精确剪掉 / K 截断 | 初次 HTTP / 耗时 | 排队 / Worker 至发布 | 最终 HTTP / 总耗时 | 终止原因 |
| --- | ---: | ---: | ---: | ---: | --- |
| 原 39 件，Top 1 第 1 次 | 1 / 38 / 0 | 200 / 6.213 s | 0.101 / 5.963 s | 200 / 6.213 s | `exact_pruned` |
| 原 39 件，Top 1 第 2 次 | 1 / 38 / 0 | 200 / 5.849 s | 0.126 / 5.694 s | 200 / 5.849 s | `exact_pruned` |
| 原 39 件，Top 1 第 3 次 | 1 / 38 / 0 | 200 / 4.246 s | 0.226 / 3.862 s | 200 / 4.246 s | `exact_pruned` |
| 原 39 件，默认 Top 5 | 39 / 0 / 0 | 202 / 25.020 s | 0.097 / 73.518 s | 200 / 74.359 s | `exact_pruned` |
| 51 件无可靠命中，试用 Top 5、K=50 | 50 / 0 / 1 | 202 / 25.079 s | 0.233 / 88.711 s | 200 / 89.459 s | `truncated_by_k` |

- Top 1 三次均返回模型 38，与全量可靠榜首一致。默认 Top 5 只有 `[38, 29, 30]` 三个可靠结果，未填满可靠榜，继续精排全部 39 件。该场景状态为精确遍历结束，`pruned_model_ids=[]`。
- K=50 使用基准中 36 件未通过门禁的真实几何，再复用其中 15 件作为不同测试记录。跑满后保留 50 条 `ALIGNMENT_FAILED` 待复核，1 条列入截断集合，`max_untested_upper=59.28013855242985`，未经精排的记录未写入可靠榜或待复核结果。
- 两个长任务初次均为 `RUNNING`，带同一任务号的 `Location`、`Retry-After: 1` 和 `Cache-Control: private, no-store`，进行中无已发布结果。任务拥有者分别收到 48 和 63 次轮询 202，随后 200 `DONE`。另一账号轮询均返回 404。试用 K=50 任务的预占在 202 时为 `RESERVED`，`used=0, in_flight=1`，发布后为 `COMMITTED`，`used=1, in_flight=0`，余 4 次；重复读取结果保持相同也不重复扣减。

### 提速裁决

**建议本话题的提速部分收尾。Step 4 独立审核通过后直接推进 Step 5。**

- 约 600 面级候选的精排中位 1.579 秒，位于方案预期的 1.4–1.7 秒。当前同机基准较 Step 1 的总耗时下降 40.2%。
- 相似件填满所请求名额并触发精确剪枝时，本轮三次 Top 1 请求均在 25 秒内返回 200。默认 Top 5 只命中 3 件时由 202 轮询承接，不能把“存在相似件”单独作为同步返回承诺。
- 真实跑满 K=50 在约 25 秒返回 202，后台从领取到发布用 88.711 秒，低于 300 秒计算时限，试用预占按 391 秒配置安全结算一次。仓库 SDK 默认轮询 240 秒，部署 Nginx 模板读取超时为 45 秒，均容纳本轮时序。代理与真实客户的同步 P95 仍按各自环境实测。[SDK](../Platform/client_sdk/README.md) · [Nginx 模板](../Platform/deploy/nginx.conf.template)
- 本轮证据支持在现行混合同步契约下继续推进。若后续实测出现明确的大幅降时需求，再单立等价并行话题，先验证 libigl Python 绑定的 GIL 行为及与入库 OCCT 池的核分配。维持 STEP-SIM-006 将 P2-b 移出本话题的决定。

### 复现与证据

在项目根以现有本地部署配置提供 `STEP_PLATFORM_DATABASE_URL`，使用 `Deploy/venv`。复跑 Step 3 的只读命令如下。复跑 Step 1、2 时，将脚本路径切到证据目录中的 `source-step1/scripts`、`source-step2/scripts`，不可替换生产模块。

~~~powershell
$env:OPENBLAS_NUM_THREADS = '1'
$query = (Resolve-Path 'Deploy/vault/queries/enterprise-1/0b967b0d2e544c45838eb54e9194b492.step').Path
$vault = (Resolve-Path 'Deploy/vault').Path
$baseline = Join-Path $env:TEMP 'step-sim-006-audit-r2-baseline-39.json'
$out = Join-Path $env:TEMP 'step-sim-006-step4-20261204/step3-39.json'
& Deploy/venv/Scripts/python.exe Platform/backend/scripts/benchmark_compare_d5.py --query-step $query --enterprise-id 1 --vault $vault --baseline $baseline --output $out
~~~

证据目录为 `%TEMP%/step-sim-006-step4-20261204/`。其中 `step1-39.json`、`step2-39.json`、`step3-39.json` 含逐件判定与各分段原始数据，`cpu-*.json` 含进程 CPU 采样，`run.json` 含状态、源文件哈希及模型卷核对，`compatibility.json` 含逐件兼容命中，`api.json` 含每次 HTTP 跳转、任务与数据库核对，`probe_compatibility.py` 和 `probe_hybrid_api.py` 为复现探针。API 探针需要可迁移的空隔离 PostgreSQL、包含本轮 `step3-39.json` 的新临时证据目录、`STEP4_TEST_DATABASE_URL`、`STEP4_EVIDENCE`、`STEP4_BACKEND`、`STEP4_SOURCE_VAULT`、`STEP4_QUERY`，以及将后端加入 `PYTHONPATH`。测试集群随后停止。

D5 定向单测使用 `Deploy/venv` 执行 `python -m unittest -q tests.test_alignment_d5`，10 项通过（9.601 秒）。`python -m compileall -q Platform/backend/app Platform/backend/scripts Platform/backend/tests`、手写源码行数门禁（88 个文件，最长 831 行）与 `git diff --check` 均通过。

### 验证边界

三个版本在本机各跑一次全量基准，HTTP 探针只验证相同查询的空载行为。51 条记录中的复用模型用来实证 K 边界，性能解读限于这批几何、其相近面数和 Windows 单任务运行。客户自然数据的同步 P95、目标环境网络及反向代理、跨进程并发与入库负载、300 秒真实超时触发、批量 SVD 在其他样本上的覆盖率均留待对应阶段验证。