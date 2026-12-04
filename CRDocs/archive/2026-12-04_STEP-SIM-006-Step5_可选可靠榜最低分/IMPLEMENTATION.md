# 当前执行交接记录

## STEP-SIM-006 Step 5 · 第 1 轮 · 2026-12-04

分支 `apple-ui`。Step 4 的状态、独立审核、实施和延期项快照已逐份核对 SHA-256 后归档。Step 4 独立审核通过，提速部分收尾。[Step 4 归档](archive/2026-12-04_STEP-SIM-006-Step4_全链路复测与提速裁决/INDEX.md) · [当前计划](../.claude/Plan.md)

### 实施内容

- `app/compare/rule.py`、`app/repository/rules.py` 增加有限分数 `min_reliable_score`（0–100）。默认关闭时省略 JSON 键，规则存储、规则回读和入队快照可继续由旧版校验器读取。启用的版本显式保存分数，包含 0。
- `app/compare/ranking.py` 按有效权重上界排序，再用二分查找整段严格低于最低分的候选。上界等于门槛的候选保留精排资格。D5 有效权重为零时，上界就是确切分，因此已知低分件跳过 `refine`，达标件仍走独立几何门禁。已精排且过门禁的低分件并入同一计数，门禁失败照常进入待复核。计数与满榜剪枝、K 截断各自归因，`termination` 仍使用原有三值。
- `app/db/models.py` 与迁移 `0005_compare_job_below_min_score` 增加可空非负整数列。升级后历史任务为 NULL，降级随列移除计数和约束并保留任务与结果。试用和企业发布事务（`quota.py`、`trial_job.py`）同时写入计数，`compare_history.py` 在网页和客户端完成响应返回。NULL 表示未启用或历史任务，0 表示启用后没有低分件。
- `RulesPage.jsx` 载入缺键历史规则时以空字符串编辑，清空后提交 `null`，输入框旁固定提示低上界的镜像件等可能被排除。结果区仅在正计数时展示「另有 N 件低于最低分未列出」。
- 《详细开发设计文档》3.4、7.1 节及数据库字段表、《相似度评判逻辑与判断标准说明》4.2、4.3 节和详细开发计划验收引用均已同步。预登记正例的第 5 类归因 `below_min_score` 保留在找回总分母。
- 已有逐件 D5 基准脚本会显式关闭最低分，以便生效规则设置门槛后仍能按全量基准计算每件几何的结果。

### 后端全量单测与 PostgreSQL 迁移

- 在 `Platform/backend` 用 `Deploy/venv` 运行 `python -m unittest discover -s tests -q`，93 项通过、0 跳过，186.359 秒。使用 PostgreSQL 18.7 临时回环集群，`STEP_PLATFORM_TEST_POSTGRES_URL` 指向隔离测试库，`OPENBLAS_NUM_THREADS=1`。环境的 Starlette TestClient 需要 `httpx2`，测试依赖按 `tests/requirements.txt` 并加 `httpx2==2.17.1` 装入临时目录，经 `PYTHONPATH` 注入。
- 75 组确定性批次分别以 Top 4 与全榜对照穷举，覆盖动态缺项、有效权重、门槛边界、精排后掉分、门禁拒绝、D5 权重为零和 K 截断。SQLite（外键启用）及 PostgreSQL 均验证 `0004 → 0005 → 0004 → 0005`、历史 NULL、允许 0、拒绝负数、原有任务与结果保留。
- ASGI 工作流使用真实 OCCT 和本机 PostgreSQL，覆盖旧规则 NULL、启用后为 0 的结果、企业同步与试用 202 轮询的正计数、任务授权及试用单次结算。另在隔离 PostgreSQL 上降级到 0004，用 Git HEAD 中的旧版规则校验器读取未启用规则和任务快照，均成功。对最低分设为 100 的单候选夹具，逐件 D5 基准仍生成 1 条精排记录。

### 前端单测、生产构建与浏览器

- `Platform/frontend` 执行 `npm.cmd test`，10 项通过。`npm.cmd run build` 成功，主包最小化后 522.31 kB，触发 Vite 的 500 kB 分包警告，gzip 后 152.83 kB。
- Edge 158，1440×1000 与 390×844，模拟 API 实测旧规则回填为空、小数保存、范围校验、清空提交 `null`、表单固定提示及结果区正计数提示。固定提示贴近字段，桌面输入上缘对齐，两种宽度下提示均完整显示。Impeccable 检测结果为 `[]`。
- 浏览器证据位于 `%TEMP%/step-sim-006-step5-browser/`，含探针与两种宽度的截图。

### 语法、行数与 Git 门禁

- `python -m compileall -q Platform/backend/app Platform/backend/alembic Platform/backend/scripts Platform/backend/tests` 通过。
- Git 已跟踪与未忽略的 `Platform/`、`Tools/` 及 `deploy.pyw` 手写源码共 93 个文件（含 JSX，排除已有自动生成迁移），最长 893 行。1000 行预警和 1500 行硬上限均未触发。
- `git diff --check` 及 `git diff --exit-code demo-v0.3.1 -- Demo/` 通过。Step 4 归档索引和本轮交接链接已核对。

### 验证边界

- 真实数据库、ASGI、OCCT 和浏览器证据来自本机隔离环境及夹具。客户真实 STEP 找回率、目标环境负载和同步 P95 留待后续阶段验收。
- 旧版规则校验器只兼容省略新键的规则及任务快照。若线上已启用门槛，降级应用前应切回未启用的规则版本并让使用新规则的在途任务结算；迁移降级只移除任务低分计数，不重写规则历史。
