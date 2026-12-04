# 当前项目状态

## 项目目标
当前正式开发主线为 `STEP-SIM-004` + `STEP-SIM-005`（均已 ADOPTED，单人独立开发）：在 `Platform/` 下交付支持多企业数据隔离、可配置 `D1–D7` 多维相似度规则、五态人工确认防刷入库、Web 三维图形化对比检查及客户端混合同步双 API 的 STEP 模型相似度对比与检索服务平台。相似度分数仅用于检索排序与差异定位，不单独等同于工程直接替代放行。

## 当前已定口径
- **讨论已全部收口**：`STEP-SIM-004`、`STEP-SIM-005` 与 `STEP-SIM-006` 均已 `ADOPTED` 归档，`PlanDocs/STATUS.md` 为 `IDLE`。
- **精排与大库优化已收口**　`STEP-SIM-006` 六步均经独立审核，已交付 D5 配准提速、可选可靠榜最低分、超时默认值统一和 3,000 / 30,000 件合成库压测。[Step 6 收口归档](../CRDocs/archive/2026-12-04_STEP-SIM-006-Step6_超时参数统一与大库压测/INDEX.md)
- **正式开发基线（v1.1）**：[详细开发设计文档](../Docs/STEP模型相似度对比与检索系统详细开发设计文档.md) + [详细开发计划](../Docs/STEP模型相似度对比与检索系统详细开发计划.md) + [当前待推进](Plan.md)。
- **已锁定的核心架构与代码逻辑（STEP-SIM-005）**：
  - 几何依赖：`cadquery-ocp-novtk`（8.0.1+，导入名 `OCP`）+ `numpy` + `scipy` + `libigl`（导入名 `igl`），移除 `pythonocc-core` 与 `trimesh`。
  - 两层进程隔离 + 轻量队列：OCCT 解析/XDE/GLB 走常驻受控子进程池（硬超时强杀重建 + 每 $N$ 任务轮换防 C++ 泄漏）；至多 $K$ 次 ICP 在任务级 Worker 进程内复用查询件 `igl.AABB` 树顺序执行（受 `compare_job_timeout` 管控）；队列直接用 PostgreSQL `FOR UPDATE SKIP LOCKED`（不引入 Redis/Celery）。
  - 并发配额与迟到拦截：`reaper_ttl > queue_wait_timeout + compare_job_timeout + 30s`；结果落库前同事务 CAS 更新 `trial_reservations` `RESERVED → COMMITTED`，失败则严禁落库/返回结果并置 `FAILED (QUOTA_EXPIRED)`。
  - 鉴权缓存与即时失效：`users.auth_version` + 有界 LRU/TTL 内存缓存（仅缓成功项，键 `HMAC-SHA256(pepper, uid:auth_version:pwd)`）+ 改密/禁用/锁定/改权递增 `auth_version` + 未命中前 IP+账号双限流。
  - 版本化特征：`model_features(model_id, feature_version, ...)` + `active_feature_version` 全局指针，升级全库就绪并增量补齐后再原子切换；首期不跨企业共享底层几何缓存。
- **前端选型**：用户于 2026-11-28 确定使用 React，三维查看器采用本地打包的 Three.js。
- **Git 现状** `feat/platform-v1` 已合并入 `main`。当前前端迭代分支为 `apple-ui`，STEP-PLAT-011～016 已独立审核通过并归档。`Demo/` 与标签 `demo-v0.3.1` 冻结保留。
- **前端 UI 改版方案已定稿**：用户已确认采用 [apple-a1-liquid-glass.html](../Docs/ui-prototypes/apple-a1-liquid-glass.html)（Apple Liquid Glass 液态流光玻璃精修版：极光弥散光场 + 悬浮液态毛玻璃顶栏/卡片 + 顶栏与二级 Tab 液态滑动胶囊动效 + 液态玻璃账户弹窗菜单与 Select + SF Pro/PingFang SC/Inter/Noto Sans SC 苹果风字体栈 + 原生 120% 舒展呼吸比例，16px 正文 / 46px 控件；原型基线 1500px，STEP-PLAT-013 后共享工作台最大宽度为 1760px）。
- **本地闭环** STEP-PLAT-008～016 已独立审核通过并归档。`PLAT-011-P2-2` 已核销。[有效延期项](../CRDocs/DEFERRED.md)
- **最近前端交付** STEP-PLAT-016 第 1 轮独立审核通过并归档：企业下拉对齐、正数徽标展示、范围切换稳定性、滚动保持与 1 秒数字动效均已闭环。本机 `Deploy/frontend` 已同步构建产物。[审核归档](../CRDocs/archive/2026-12-03_STEP-PLAT-016_企业切换动效与滚动稳定性/INDEX.md)
- **一键本地部署与构建面板**：根目录 `deploy.pyw` 打开 Windows 桌面部署面板，部署逻辑由 `Tools/Scripts/DeployActions.py` 执行。工作台仍由 Nginx 和 FastAPI 独立提供。`Tools/BuildPanel.bat` 为构建面板入口。`STEP-TOOLS-001` 已由用户独立实际操作确认并归档为 `APPROVED`，与 `STEP-PLAT-011`～`014` 的前端改造任务边界分离。

## 未决前提（阶段 1 签认冻结）
- 客户 20–50 件真实 `.stp` 样本盘点（协议、语义 PMI 可读率、材料填写率、闭合/开壳/多实体占比、单件 OCCT 与单次 `igl` ICP 耗时）。
- 唯一首期部署目标（Linux Docker / Windows Server）二选一；单方缺失默认策略、审核角色粒度、注册防刷门槛、公共演示库来源、规则作用域、预登记正例集（20–30 组）及找回率/P95 门槛。
- 报价单发客前桌面 Excel 预览分页；Demo 17:24 修复包如仍需演示待实机确认。

## 最近交付索引
- [当前待推进](Plan.md) · [详细开发计划](../Docs/STEP模型相似度对比与检索系统详细开发计划.md) · [详细开发设计文档](../Docs/STEP模型相似度对比与检索系统详细开发设计文档.md)
- [STEP 平台部署帮助](../Docs/STEP平台部署帮助.md)：Windows 桌面部署面板（`deploy.pyw`）、`Deploy/` 目录说明、日常启停与维护注意点
- [STEP 平台操作帮助](../Docs/STEP平台操作帮助.md)：Windows 本地部署、管理员初始化、浏览器及 SDK 测试步骤（含 5.6 节 `Deploy/` 日常使用）
- [多企业平台模块记忆](contexts/08-similarity-platform.md) · [Demo 模块记忆](contexts/07-customer-demo.md)
- [决定记录](../PlanDocs/DECISIONS.md) · [STEP-SIM-006 归档](../PlanDocs/STEP-SIM-006/STATUS.md) · [STEP-SIM-005 归档](../PlanDocs/STEP-SIM-005/STATUS.md) · [STEP-SIM-004 归档](../PlanDocs/STEP-SIM-004/STATUS.md)

## 下一步
1. 按需另立应用层大库治理话题，跟踪 `SIM-006-P3B-FOLLOWUP`。优先治理粗排与待复核响应规模，再按复测结果评估数据库硬过滤。[有效延期项](../CRDocs/DEFERRED.md#step-sim-006-大库治理跟踪项)
2. 客户样本和服务器清单到位后，执行阶段 1 样本盘点、正例集和目标环境契约签认。
3. 阶段 1 冻结后进行阶段 4 目标环境联调，完成现场六大验收并跟踪 [有效延期项](../CRDocs/DEFERRED.md)。
