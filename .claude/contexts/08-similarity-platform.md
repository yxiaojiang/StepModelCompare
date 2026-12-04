# 模块上下文：多企业 STEP 相似度对比与检索平台（STEP-SIM-004 / 005）

## 模块职责
面向多企业服务端部署的正式 STEP 相似度对比与检索系统（单人独立开发，目录 `Platform/`），整合：
1. 可配置 `D1–D7` 多维特征引擎 + 独立安全门禁 + 动态有效权重上界剪枝 + `model_features` 版本隔离；
2. 注册登录（HMAC+`auth_version` 短缓存）、企业与邀请码、无邀请码 5 次 CAS 并发安全限额、跨企业 SQL 强隔离、五态待审入库台账与规则配置后台；
3. Three.js 三维图形化对比工作台与客户端混合同步双 API（批量上传待审 + 单件 STP 对比）。

## 输入 / 输出
- **输入**：客户端或服务端上传的 `.stp`/`.step` 零件模型、企业/用户/邀请码凭证、服务端 `D1–D7` 百分比与缺项规则配置。
- **输出**：版本化 `model_features` 与 GLB 预览缓存、百分制综合相似度与分项有效权重得分拆解、「待复核」分流结果、6 项必记模型台账、Web 三维并排/双色叠加视图及客户端混合同步 JSON 响应（`200` 或 `202 + job_id`）。

## 关键工程约束（已采纳，实施不可违背）
- **真实依赖与两层隔离**：`cadquery-ocp-novtk`（导入名 `OCP`）+ `numpy` + `scipy` + `libigl`（导入名 `igl`），不使用 `trimesh`/Redis/Celery。OCCT 解析/XDE/GLB 导出走常驻受控子进程池（硬超时强杀重建 + 每 $N$ 任务轮换）；至多 $K$ 次 ICP 在任务级 Worker 内复用查询件 `igl.AABB` 树顺序执行（受 `compare_job_timeout` 管控）；任务队列用 PostgreSQL `FOR UPDATE SKIP LOCKED`。
- **维度、缺项与版本隔离**：`D1–D7` 可独立设百分比 + 左右手性/对称歧义独立门禁；严格区分双方缺失与单方缺失（显式标未核实，默认 0 分保守计分），$V(q,m)=\emptyset$ 禁除零转「特征不足/待复核」；上界剪枝按重分配有效权重 $W'_{\text{D5}}(q,m)$ 计算，区分 `exact_pruned` 与 `truncated_by_k`；特征按 `model_features(model_id, feature_version)` 隔离，升级全库就绪并增量补齐后原子切换 `active_feature_version`。
- **并发配额与安全**：`reaper_ttl > queue_wait_timeout + compare_job_timeout + 30s`；写结果前同事务 CAS 更新 `trial_reservations` `RESERVED → COMMITTED`，`rowcount == 0` 严禁落库/返回结果并置 `FAILED (QUOTA_EXPIRED)`；有界队列满额预占前直返 `503 QUEUE_FULL`；鉴权短缓存仅缓成功项（有界 LRU，键 `HMAC-SHA256(pepper, uid:auth_version:pwd)`），状态变更递增 `auth_version` 即时失效，未命中前叠加 IP+账号双限流；严禁 URL 传密；首期不跨企业共享底层几何缓存。

## 已验证事实
- `Demo/.venv` 实装 `cadquery-ocp-novtk 8.0.1.1.0` + `numpy` + `scipy` + `libigl`，包含 `STEPCAFControl_Reader`、全部 `XCAFDoc_*Tool`、`BRepAdaptor_Surface` 及 `igl.AABB`。
- `Demo/src/alignment.py` 不调用 OCCT，纯基于 `numpy`/`scipy`/`igl` 运算；`Demo/src/` 已验证毫米统一、24 初值右手系 ICP 与 GLB 矩阵 $C_{\text{新}} T C_{\text{旧}}^{-1}$。
- `STEP-PLAT-001` 已通过独立审核，首版迁移和队列行锁已在本机 PostgreSQL 复测。证据见 [审核归档](../../CRDocs/archive/2026-11-27_STEP-PLAT-001_后端骨架与OCCT解析池/INDEX.md)。
- `STEP-PLAT-002` 已独立审核通过。查询树复用、双层共用截止值与进程回收已复测，两项 P2 均关闭。证据与环境边界见 [审核归档](../../CRDocs/archive/2026-11-27_STEP-PLAT-002_任务级对比Worker与P2收口/INDEX.md)。
- `STEP-PLAT-003` 对应阶段 2.2，已独立审核通过。OCCT 子进程提取毫米制 D1–D4、D6–D7，导出 D5 采样网格与 GLB。全局指针由 `feature_catalog` 单例持有，入库与切换通过 PostgreSQL 行锁互斥，版本重提取先全量后增量。真实提取版本为 `1.0.0`，第二版本只在事务用例中模拟。详见 [独立审核归档](../../CRDocs/archive/2026-11-27_STEP-PLAT-003_特征提取与版本化存储/INDEX.md)。

- `STEP-PLAT-004`（2.3/2.4）已独立通过。门禁与 D5 权重独立，只有过门禁的候选能形成可靠榜尾。未知 PMI 与不可区分的零公差在评分侧处理，原特征版本保持兼容。见 [独立审核归档](../../CRDocs/archive/2026-11-28_STEP-PLAT-004_D5精排与动态评分剪枝/INDEX.md)。
- `STEP-PLAT-005` 阶段 3 首切片已独立通过。Basic/JWT 回查账号版本，短缓存和双限流按进程生效，模型与试用查询共用范围守卫。见 [审核归档](../../CRDocs/archive/2026-11-28_STEP-PLAT-005_鉴权隔离与试用配额/INDEX.md)。
- `STEP-PLAT-006` 已独立审核通过。入库按企业锁定容量和活跃态 MD5 去重，管理员审核后由后台索引。规则企业覆盖优先，入队固定规则、特征版本和身份快照。Web 默认异步，客户端默认混合等待，两者共享队列和 5 次试用预占。轮询按账号、来源和实时身份授权，候选读取和选中继续施加可见性守卫；常驻调度处理对比、索引和超时回收。本机 PostgreSQL 18.7 与 ASGI 复测 64 项通过（16 项真实数据库用例，自制 STEP 夹具）。见 [独立审核归档](../../CRDocs/archive/2026-11-28_STEP-PLAT-006_五态入库与对比调度/INDEX.md)。

- `STEP-PLAT-007`（4.1）已独立审核通过。React 工作台已联通上传、轮询、候选与分项、同步双视口和选中回传。成功 Web 任务的查询件 GLB 随原件存放，候选按任务冻结的特征版本及实时可见性读取。仅通过门禁的右手系刚体矩阵可用于叠加。Windows 并发路径校验与 Worker 等待已复测。见 [独立审核归档](../../CRDocs/archive/2026-11-28_STEP-PLAT-007_React三维对比工作台/INDEX.md)。

- `STEP-PLAT-008` 可视化管理后台独立通过。五态台账、逐件审核和直传审计已接通，企业台账按登录身份限定本企业，检索和预览继续使用已入库状态守卫。真实 PostgreSQL 18.7 的四角色 ASGI 回归通过。见 [审核归档](../../CRDocs/archive/2026-11-28_STEP-PLAT-008_可视化管理后台/INDEX.md)。

- `STEP-PLAT-009` 公开注册防刷与管理员初始化已独立审核通过。注册持久开关默认关闭，验证码与 IP 限流采用单进程边界，注册后五次对比与邀请码升级、CLI 幂等提权和旧凭证撤销均已复测。见 [审核归档](../../CRDocs/archive/2026-11-28_STEP-PLAT-009_公开注册防刷与管理员初始化/INDEX.md)。

- `STEP-PLAT-010` 客户端 SDK 与本地仿真已独立审核通过。Windows PowerShell 7 使用 Nginx 托管前端并代理同源 API，PostgreSQL 队列随 FastAPI 启停。Python 与 PowerShell 流式调用支持 200/202 和选中回写。查询文件清理默认干跑，取得 PostgreSQL 事务级独占锁后复查任务与模型引用。Chrome/Edge 本机软件 WebGL 冒烟已完成。[审核归档](../../CRDocs/archive/2026-11-28_STEP-PLAT-010_客户端SDK与本地仿真部署/INDEX.md)

- STEP-PLAT-014 已独立审核通过。模型列表翻页保留浏览器滚动位置，固定顶栏透出下方内容。管理后台显示时每 5 秒更新当前企业范围统计，数值变化时数字向上滚入，待审角标为 0 时显示灰色。浏览器证据来自 Edge 与本地 API 夹具。[审核归档](../../CRDocs/archive/2026-12-03_STEP-PLAT-014_台账局部翻页与统计动效/INDEX.md)
- STEP-PLAT-015 第 2 轮已独立复审通过并归档。管理员企业接口返回各企业的 `pending_total`，正数在企业选项中显示徽标。后台活动且页面可见时每 5 秒更新，瞬时错误保留同令牌快照，审核、直传和手动刷新后联动重查两处计数。浏览器证据来自 Edge 模拟 API，后端回归使用本机临时 PostgreSQL。 [审核归档](../../CRDocs/archive/2026-12-03_STEP-PLAT-015_企业待审核数量徽标/INDEX.md)
- STEP-PLAT-016 第 1 轮已独立审核通过并归档。在三个企业选择器中恢复原有左对齐，展开菜单仅对正数显示右侧徽标；切换企业时保留旧统计、标签栏、表格高度与滚动条槽位，目标结果返回后以 1 秒非线性向上数字轨道更新，迟到响应不会覆盖最后选择，缩减动态效果下禁用动画。本机 `Deploy/frontend` 与 `Platform/frontend/dist` 的 5 个产物 SHA-256 一致，Edge 158 模拟 API 的桌面、窄屏、原生回退、慢请求、非零滚动、503 重试和 reduced-motion 证据已通过。 [审核归档](../../CRDocs/archive/2026-12-03_STEP-PLAT-016_企业切换动效与滚动稳定性/INDEX.md)

- `STEP-SIM-006` 六步独立审核通过。D5 提速与可选可靠榜最低分已交付，默认 `K=50`，同步、排队、计算和预占回收时限为 25 / 60 / 300 / 391 秒。30,000 件合成库三条排序路径逐项一致，默认规则粗排 10.713–11.320 秒，D3 缺项轮询 31.04 MB。真实客户数据和并发仍按阶段 1 / 4 验收。[Step 6 归档](../../CRDocs/archive/2026-12-04_STEP-SIM-006-Step6_超时参数统一与大库压测/INDEX.md)

## 待推进与待验证
- 大库应用层治理 `SIM-006-P3B-FOLLOWUP` 待另立话题，优先治理粗排与待复核响应规模。[有效延期项](../../CRDocs/DEFERRED.md#step-sim-006-大库治理跟踪项)
- STEP-PLAT-011～016 的前端改造已独立审核通过并归档。`PLAT-011-P2-2` 已核销。
- STEP-PLAT-012 已实施台账下拉即时筛选、30 条分页和审核结果随台账刷新。浏览器刷新恢复当前会话的主标签与后台子标签。2026-12-03 按用户要求移除三维工作台顶部工程边界提示条。已通过[独立审核](../../CRDocs/archive/2026-12-03_STEP-PLAT-012_台账与标签页交互调整/INDEX.md)。
- STEP-PLAT-013 已实施按所属企业汇总台账四项指标和待审角标、扩展三维画布和顶栏、管理后台首次加载统一等待，已完成[独立审核归档](../../CRDocs/archive/2026-12-03_STEP-PLAT-013_企业台账汇总与工作台交互/INDEX.md)。
- 客户端 SDK 轮询非 200/202 或网络中断时的任务编号提示由 `PLAT-010-P2-1` 跟踪。
- 表单上传代理限流和 Starlette 升级兼容由 `PLAT-006-P2-1` 跟踪。目标环境 PostgreSQL、HTTPS/可信代理、多进程限流、原件保留和孤立文件处置见 [延期项](../../CRDocs/DEFERRED.md)。
- 客户 20–50 件真实 `.stp` 的协议/PMI/材料/闭合性分布，以及单件 OCCT 与单次 `igl` ICP 实测耗时（不可由本地闭环替代）；
- 唯一首期部署目标（Linux Docker / Windows Server）、单方缺失默认策略、审核角色粒度、注册防刷门槛、规则作用域、预登记正例集（20–30 组）及找回率/P95 门槛。

## 入口文件
- [本地仿真部署](../../Platform/deploy/README.md) · [客户端示例](../../Platform/client_sdk/README.md)
- [Windows 桌面部署](../../deploy.pyw)：Tkinter 管理环境检测、部署、健康检查和启停，复用 `Deploy/` 的配置与状态文件；关闭面板后平台服务继续运行。`STEP-TOOLS-001` 已独立实操确认并归档为 `APPROVED`，不与前端 `STEP-PLAT-011`～`014` 混并。
- [前端 Apple Liquid Glass 定稿原型](../../Docs/ui-prototypes/apple-a1-liquid-glass.html)：已确认的前端改版视觉与交互基线（含滑动 Tab 胶囊、液态玻璃菜单、苹果字体栈与 120% 舒展比例）
- [当前代码审核状态](../../CRDocs/STATUS.md)
- [STEP 平台操作帮助](../../Docs/STEP平台操作帮助.md)：面向测试人员的环境配置、启动顺序、工作台操作、管理员 API 与边界说明
- [详细开发设计文档](../../Docs/STEP模型相似度对比与检索系统详细开发设计文档.md)
- [详细开发计划](../../Docs/STEP模型相似度对比与检索系统详细开发计划.md) · [当前待推进](../Plan.md)
- [精排性能与大库扩展方案说明](../../Docs/STEP模型对比精排性能与大库扩展方案说明.md) · [精排性能与大库扩展详细优化计划](../../Docs/STEP模型对比精排性能与大库扩展详细优化计划.md)
- [STEP-SIM-006 归档](../../PlanDocs/STEP-SIM-006/STATUS.md) · [STEP-SIM-005 归档](../../PlanDocs/STEP-SIM-005/STATUS.md) · [STEP-SIM-004 归档](../../PlanDocs/STEP-SIM-004/STATUS.md)
- [相似度标准说明](../../Docs/STEP模型相似度评判逻辑与判断标准说明.md) · [开发报价单](../../Docs/STEP模型相似度对比与检索系统开发报价单.xlsx)
