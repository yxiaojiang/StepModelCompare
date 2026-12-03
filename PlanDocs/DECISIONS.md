# 已采纳的计划决定

## DIR-001（2026-10-28）先做碰撞实测，再按顺序补闭环

这次讨论发生在本目录建好之前，收口后补记在这里。

**决定**：停止打磨已经通过的 M13 列宽。不另写 `Docs/` 基线。工程保存往后放。碰撞先做收窄后的单点实测，不在实测这一步替换正式间隙。

**顺序**：

1. 在 `.claude/Plan.md` 写 M1/M2 达成度，并改掉根目录 `Plan.md` 文首过时的下一步。
2. 安装 FCL 并确认 CMake 找到它。用现有连杆 STL（米转毫米）和现有 4 个焊枪球，对一个夹具网格测一次距离和耗时。不新做圆柱或锥体焊枪。
3. 再按根目录 `Plan.md` 的 M10 规则替换正式间隙。报出的数字来自精确检测，包围盒只丢掉明显离得远的一对。列出会改基准的测试。72 组自转扫描按实测决定是否进后台；拖拽预览按设计走工作线程，只保留最新请求。
4. 运动学金样改为从 URDF 读关节原点，并比较完整姿态。
5. 播放时用烘焙连杆变换驱动外形。
6. 工程保存先做 JSON。
7. 用一段话结束 3D PDF 的悬置，并加 T 型接头自动回归。

**未决假设**：J2/J3 耦合符号仍是 +1，没有示教器对拍（`RISK-001`）。回退段低于 5 mm 仍可能是包围盒误报（`RISK-002`）。单点耗时还没有测到。

**计划位置**：`.claude/Plan.md`、`.claude/SessionBrief.md`。

---

## DIR-002（2026-11-01）动态导入外部 STEP 工位与选边闭环，后续解耦 FANUC 机型

**决定**：
不另写 `Docs/` 基线。严禁从纯 STEP 几何中逆向推测机器人运动学。分阶段推进：阶段一（P0）前置拆分 `ShellWindow.cpp`，打通动态 STEP 整工位替换与追加导入，接通视口点边生成焊缝与路径，并闭环 `M14-014` 与 `M14-015`；阶段二（P1）聚焦 FANUC 家族机型扩展，不新建 `RobotModelRegistry` 包装类，直接在 `RobotModel` 结构内解耦 3 处底层 M-10iA 硬编码。

**顺序**：

1. **第 1 步（P0-A，拆分 `ShellWindow.cpp` + 整工位动态替换导入 + 视口选边建缝闭环）**：
   - 先将 `src/ui/ShellWindow.cpp`（993 行）的菜单与工具栏构建拆分为 `src/ui/ShellWindowChrome.cpp`，修改 `CMakeLists.txt`，将主文件降至 600 行以内；
   - 修正整工位替换命令（`ImportSceneAndReplaceRobotCommand`）：非空文档下清空并快照 `sceneNodes`、`seams`、`controllers` 与 `MainWindow` 选中状态，`undo()` 完整恢复四者，命令内不调用 `cadKernel_.clear()` 以免使旧句柄失效；修正 `ShellWindow::refreshFromDocument()` 的 `sceneChanged` 比对判定；
   - 在 `OcctCadKernel::importStep` 全流程接入 `olp::io::utf8ToPath`（闭环 `M14-015`），激活主界面「导入...」动作，并在新导入动作与 `loadSample` 补齐 `confirmDiscardIfDirty()`（闭环 `M14-014`）；
   - 在 `ShellWindow` 中将 `OcctViewport::edgePicked` 信号接通 `CreateSeamFromPickedEdgeCommand`，并在 `rebuildProgramTree` 补齐 `seam.id`，打通「导入 STEP → 点边生成焊缝 → 生成路径 → 仿真/导出」端到端闭环，补齐无头自动化单测。
2. **第 2 步（P0-B，工件/夹具追加导入）**：
   - 在 `WorkcellLayoutService` 中新增可撤销的追加零件/夹具命令，支持区分 `CollisionRole::Workpiece` 与 `CollisionRole::Fixture` 角色并在文件菜单提供追加子入口。
3. **第 3 步（P1，FANUC 家族多机型参数扩展与 3 处硬编码解耦）**：
   - 不新建类，在 `RobotModel` 内部扩展机型定义；解耦 `FclCollisionQueries.cpp:225-249`（连杆前向几何尺寸）、`OcctViewport.cpp:307-338`（按 `modelId` 索引网格缓存）与 `ShellWindow.cpp:449-460`（点动滑条限位范围）三处硬编码，在 UI 属性面板提供机型切换。

**未决假设**：
第三方无关键字 STEP 默认在 `(0, 0, 0)` 放置机器人；属性面板微调实体 Transform 暂不阻塞第 1 步；阶段二新机型连杆 STL 网格需控制在 5 MB 以内。

**计划位置**：`.claude/Plan.md`、`.claude/SessionBrief.md`。

---

## DIR-003（2026-11-04）软件单文件安装包打包发布与沙盒装配方案（Inno Setup + 运行沙盒）

**决定**：
采用业界成熟的标准向导式单文件安装包交付规范（摒弃启动解压到 Temp 的伪单文件方案）。选用本机已有的 Inno Setup 6 编译单一可执行文件 `SiFastSuiteOLP_Setup_v0.1.0.exe`。安装后将主程序、全套依赖库、Qt 平台插件及附带的 `SampleScenes` 完整展开至安装目录。
通过“31 个 vcpkg DLL 全量收集 + App-Local VC143 CRT + windeployqt 抽取 + `qt.conf` 隔绝”装配绿色沙盒；通过“`src/io/Utf8Path.cpp` 下沉至 `olp_core` + UTF-8 路径自适应函数 `resolveWorkspaceOrAppDir()` + `SampleSession` 写出重定向至临时目录”彻底解耦源码绝对路径硬编码、避免中文路径乱码、杜绝 UAC 写保护阻断与卸载残留。

**顺序**：

1. **第 0 步（前置收口）**：
   - 先按 `CRDocs/REVIEW.md` 修复 `DIR-002-STEP-IMPORT-001`（闭环 `DIR-002-001` 与 `DIR-002-002`），完成审核并取得 `APPROVED`，确保基线干净。
2. **第 1 步（P0-Path，UTF-8 路径自适应与会话输出目录解耦）**：
   - 将 `src/io/Utf8Path.cpp` 下沉编入 `olp_core`（头文件与命名空间保持 `olp::io` 不变），新增统一返回 UTF-8 `std::string` 的 `resolveWorkspaceOrAppDir()`；
   - 改造 `src/device/RobotModel.cpp` 接入 `resolveWorkspaceOrAppDir()`，并将第 107、142 行 `std::ifstream` 改为通过 `olp::io::utf8ToPath` 打开；
   - 改造 `src/ui/SampleSession.cpp`：读取 `SampleScenes/` 使用 `resolveWorkspaceOrAppDir()`；在沙盒环境下将导出的 `WELD_001.ls` 与 `WELD_001_Preview.html` 写向 `std::filesystem::temp_directory_path() / "SiFastSuiteOLP"`，在源码开发环境下保留 `wsRoot + "/build/..."`；
   - 补齐路径自适应与输出重定向单测，确保 `Tools/Compile.bat` 全量测试全绿。
3. **第 2 步（P0-Staging，31 个 vcpkg DLL + CRT 沙盒完整装配与验证）**：
   - 编写纯英文 `Tools/package_stage.bat`：执行 Release 构建、调用 `windeployqt` 部署 Qt 运行时（剔除 `Qt6PrintSupport`）、拷贝全部 31 个 vcpkg DLL（24 个 OCCT 库 + `ccd.dll` + 6 个底层图形库）、拷贝 VS2022 `Microsoft.VC143.CRT` 运行时 DLL、镜像拷贝 `SampleScenes/` 与 `resources/`；
   - 在屏蔽 Qt/vcpkg `PATH` 的独立终端中执行 `build/dist/SiFastSuiteOLP.exe --verify`，验证工位 STEP 载入与仿真全流程通过，测试含中文路径的沙盒运行。
4. **第 3 步（P0-Installer，Inno Setup 单文件安装包与安装/卸载闭环）**：
   - 编写 `installer/SiFastSuite.iss` 配置；
   - 编写纯英文 `Tools/Package.bat` 串联装配与 `ISCC.exe` 编译，生成 `build/installer/SiFastSuiteOLP_Setup_v0.1.0.exe`；
   - 执行真实安装与卸载测试，确认安装后展开完整、桌面快捷方式秒开、卸载后安装目录无残留文件。

**未决假设**：
OCCT 8.0 在清空环境变量后无隐式资源文件依赖，第 2 步沙盒验证予以最终实测闭环。

**计划位置**：`PackagePlan.md`、`.claude/Plan.md`、`.claude/SessionBrief.md`。

## STEP-SIM-001（2026-11-18）STEP 相似检索与历史数据复用

**状态**　ADOPTED。已被 STEP-SIM-002 部分替代。以旧件发布修订直接替代新设计，取代下述字段复用主目标和主指标。独立标注、关联抽查、几何分组、人工复核、区间统计和平台增量投资评估继续沿用。以下保留原决定。选一个代表性零件族和一类成熟资料先做离线试点，以正确版本的字段复用命中作为主要业务指标。按盘点与定标、离线原型、基础版试点、可选内网平台的顺序实施。

**未决假设**　尚无客户样本实测。资料关联正确率、各字段门槛及样本量待阶段 1 签认，样本不足时仅作可行性评估。30 秒 P95、增量聚簇开销、跨类名额对同形件的影响及平台保守回收期均待验证。首批字段的风险层由客户确认。

**定稿**　[STEP 三维模型相似检索与历史数据复用实施方案](STEP-SIM-001/STEP模型相似检索与历史数据复用实施方案.md)

## STEP-SIM-002（2026-11-18）STEP 模型相似度判断与旧模型直接替代

**状态**　ADOPTED。第 3 轮审核收敛，用户已确认采纳。

**决定**　工程师提交新 STEP 和经确认的替代需求单。按实际尺寸、形状和接口检索候选。仅当拟采用修订的实际几何、受控图纸、工况及成熟资料满足本次必查条件时建议采用。负责人确认后停止推进新设计，使用指定旧件修订并登记新使用位置。

**顺序**　定场景与定标约 2–3 周，离线原型约 3–4 周，资料接入与盲测约 2–3 周。基础试点预计 7–10 周。风险上界目标低于 10% 时重估采样工期。达到验收及投资条件后评估启动可选内网平台，另约 3–5 周。

**未决假设（阶段 1 签认）**

- 人工核查负担按正例查询计，须同时考虑第 3 类「待核定」和第 4 类「仅在待复核区」。合计上限及数值待客户签认，可增设合计上限或直接以合计值作为上限，防止分类转移掩盖实际工作量。
- 新设计阶段能否填出由工程负责人确认的替代需求单，先用 3–5 个真实查询试填。
- 能否取得当年设计时点的任务书、图纸及相邻件资料，决定可以独立还原和标注的真实正例数量。
- 客户可接受的误推荐风险上界和预计建议率待签认，两者决定正例需求量与工期。实际风险上界以盲测中给出建议的独立查询数和观察到的错误数计算。

**当前交付**　[实施方案](../Docs/STEP模型相似检索与历史数据复用实施方案.md) · [客户汇报](../Docs/STEP模型检索与历史数据复用_客户汇报.pptx)

**收口归档**　[定稿](STEP-SIM-002/STEP模型相似检索与历史数据复用实施方案.md) · [终审及历轮审核](STEP-SIM-002/REVIEW.md) · [采纳提案](STEP-SIM-002/PROPOSAL.md) · [汇报版本](STEP-SIM-002/STEP模型检索与历史数据复用_客户汇报.pptx)

## STEP-SIM-003（2026-11-18）STEP 相似检索与三维对比 Demo

**状态**　ADOPTED。Grok 第 3 轮审核收敛，用户确认按收敛方案整理计划并在新对话开工。

**决定**　交付单机、可断网运行的本地 Web Demo，使用 HTML 和 Three.js、Python 和 FastAPI、OCCT 及 SQLite。历史库建议预置同一零件族的 30–50 件 STEP。上传后自动触发本地比对，展示最多五个几何候选及整体双向偏差。候选支持联动并排及同坐标双色叠加，对齐歧义或失败的候选列入待复核并保留并排查看。孔位样例的页面数值与彩排从同一次双向采样取登记孔区的最大偏差。页面明确几何排序的用途，自制件标为「演示样例」。正式采用判断、试点顺序和试点技术选型按 STEP-SIM-002 的范围办理。

**顺序**　先用建议 3–5 个开发样本验证 STEP 解析、多初值刚体对齐、GLB 坐标换算、叠加和孔区采样。再接入完整历史库和上传界面。冻结演示库、程序版本与参数后，用普通上传入口在演示机彩排，检查前五找回、孔区读数、歧义分支、解析失败和断网运行。

**未决假设**

- 姿态去重容差必须严于相应的姿态歧义阈值。两者与拟合和采样条件一起用开发样例验证后冻结。歧义样例须实际产生至少两个合格且足够不同的姿态。
- 客户 STEP 未到时，以明确标识的自制样例验证和展示流程，演示结论只覆盖这批样例。客户文件兼容性、对齐效果、目标机耗时及断网运行待实测。
- 入围数量 K、排序参数、采样和拟合阈值由开发样例确定。前五找回和孔区数值等彩排结果仅用于该版本及演示集。

**定稿与交接**　[采纳提案](STEP-SIM-003/PROPOSAL.md) · [终审及历轮审核](STEP-SIM-003/REVIEW.md) · [收口状态](STEP-SIM-003/STATUS.md) · [开工计划](../.claude/Plan.md)

## STEP-SIM-004（2026-11-27）可配置多维 STEP 相似度评判标准、多企业对比服务平台与工期报价方案

**状态**　ADOPTED。Neon 第 2 轮独立复审收敛，用户已明确确认采纳收口。

**决定**　面向客户看 Demo 后的正式平台建设需求，交付支持多企业数据隔离、可自由配置百分比权重、待人工确认防刷入库及客户端双 API 的 STEP 相似度对比与检索服务平台（商务报价 92 人/天 × ¥2,895/人/天 = ¥266,340.00，双人并行规划周期约 10–12 周）：

- **评判标准与计算内核**：统一为 `D1–D7` 共 7 个可独立设置百分比权重维度（D1 基本信息、D2 三维体积、D3 三维标注 PMI、D4 曲面特性[面积+类型分布+合并面数]、D5 三维对齐表面吻合度、D6 主轴 OBB、D7 局部孔系拓扑）+ 独立于百分比之外的安全门禁（右手系刚体防镜像 + 多姿态歧义转「待复核」）。结构化持久化 `模型特征值` 实现改权重免重解析；严格区分“双方缺失（可重分配/D3 转 D7）”与“单方缺失（显式标未核实，默认保守计 0 分）”，并设 $V(q, m)=\emptyset$ 防除零兜底；启用 D5 时按重分配后有效权重 $W'_{\text{D5}}(q, m)$ 计算真实上界 $U(q, m)$，区分精确剪枝终止（`exact_pruned`）与上限 $K$ 近似截断（`truncated_by_k`，计入检索找回分母）。
- **多企业服务与双端接口**：落实客户截图应用模式 1)–7) 条。无邀请码试用账户 Web 端与客户端对比 API 共享 5 次限额（仅检索公共演示库），采用 `used_count + in_flight_count < 5` 入口短事务预占 + 成功实扣/失败回滚防并发穿透；跨企业严格按 `enterprise_id` 与 `APPROVED` 状态隔离，管理员全可见；客户端批量上传接口与对比接口强制 HTTPS Header/Body 或 Token 鉴权（严禁 URL 传密、日志脱敏、防爆破锁定）；STEP 解析隔离在带硬超时、内存与面片熔断的独立 OCCT 子进程；入库采用 `PENDING → INDEXING → APPROVED / PARSE_FAILED` 及 `REJECTED` 五态流转与企业内重复 MD5 幂等去重；Web 工作台固定显示工程边界提示。
- **与前序决定衔接**：本次平台建设不再将 `STEP-SIM-002` 的“必填工程替代需求单、三档工程替代自动判定、60 正例历史盲测及平台回收期前置测算”作为前置阻塞条件；若未来叠加自动工程替代放行建议，仍按 `STEP-SIM-002` 补齐。继续沿用“相似度不单独替代工程负责人确认”、`STEP-SIM-003` 已验证几何对齐与坐标换算内核、以及解析失败/截断/待复核计入验收分母等底线；`STEP-SIM-002` 原基线实施方案与 PPT 暂不覆写。

**顺序**　双人并行约 10–12 周分四阶段推进：阶段 1 客户样本盘点与安全/接口/规则契约冻结（1.5–2 周）→ 阶段 2 多维特征引擎与动态有效权重评分内核（3.5–4 周，对应模块一 37 人/天）→ 阶段 3 多企业权限、五态待审台账与服务端规则后台（3–3.5 周，与阶段 2 中后段并行，对应模块二 31 人/天）→ 阶段 4 三维图形化对比工作台、客户端双 API 与联调验收交付（2.5–3 周，对应模块三 24 人/天）。

**未决假设（阶段 1 签认冻结）**

- 客户真实历史 `.stp` 的协议分布（AP203/214 vs AP242）、PMI 携带率、材料填写率、单/多闭合实体与开壳/装配体占比及单文件体积上限，待阶段 1 样本盘点实测。
- 单方缺失默认计分策略（默认 0 分 vs 中性分 vs 重分配）、待审队列审核角色粒度（全局系统管理员 vs 企业管理员）、无邀请码自助注册防刷门槛、公共演示库来源及规则按全局还是按企业配置，待阶段 1 签认。
- 客户端调用形态、并发规模、Top-1/Top-N 返回契约与「对比选中次数」回传约定，以及目标部署服务器环境清单，待阶段 1 确认。
- 无邀请码预占超时回收器的回收阈值须严格大于“排队等待上限 + OCCT 单件解析硬超时”，避免慢速合法请求被误回收。
- 报价单 Excel 已清理 `N14` 并写入 19 处公式缓存值，对外正式发件前由用户在桌面 Excel 打开复查跨页打印版式。

**对客交付与开发基线**　[相似度评判逻辑与标准说明](../Docs/STEP模型相似度评判逻辑与判断标准说明.md) · [系统开发报价单（¥266,340）](../Docs/STEP模型相似度对比与检索系统开发报价单.xlsx) · [详细开发设计文档](../Docs/STEP模型相似度对比与检索系统详细开发设计文档.md) · [详细开发计划](../.claude/Plan.md)

**收口归档**　[采纳提案](STEP-SIM-004/PROPOSAL.md) · [终审及历轮审核](STEP-SIM-004/REVIEW.md) · [收口状态](STEP-SIM-004/STATUS.md)

## STEP-SIM-005（2026-11-27）STEP-SIM-004 技术架构与代码逻辑修正：并发配额守卫、分层进程隔离、鉴权缓存与版本化特征

**状态**　ADOPTED。Neon 第 2 轮独立复审收敛，用户已明确确认采纳收口。

**决定**　面向单人独立开发，对 `STEP-SIM-004` 的底层技术框架、并发状态机、进程隔离与数据版本逻辑做四项工程修正（不改 `STEP-SIM-004` 功能范围与 `D1–D7` 业务口径）：

- **配额 CAS 守卫与迟到结果拦截（S5-1）**：定义涵盖查询件解析与全部至多 $K$ 次精排的任务级总硬超时 `compare_job_timeout`，规定 `reaper_ttl > queue_wait_timeout + compare_job_timeout + 30s`；任务结果落库前在同一短事务内执行 `trial_reservations` `RESERVED → COMMITTED` CAS，若 `rowcount == 0` 严禁写入/返回 `compare_results`，直接置 `FAILED (QUOTA_EXPIRED)`；回滚与超时回收同样受 `status='RESERVED'` CAS 守卫。
- **鉴权短时缓存与即时失效（S5-2）**：`users` 表新增 `auth_version` 列；仅缓存校验成功项（使用有界 LRU/TTL 内存缓存，如 `maxsize=10000`），键采用 `HMAC-SHA256(server_pepper, f"{user.id}:{user.auth_version}:{plaintext_password}")`；改密、禁用、触发锁定、改企或改权均同事务递增 `auth_version` 即时失效；未命中进 Argon2id 前叠加 IP + 账号双限流。
- **两层进程隔离、真实依赖与单人轻量队列（S5-3）**：几何依赖修正为 `cadquery-ocp-novtk + numpy + scipy + libigl`（剔除 `pythonocc-core` 与 `trimesh`）；OCCT 解析/XDE/GLB 导出走常驻受控子进程池（硬超时强杀重建 + 每 $N$ 任务优雅轮换防 C++ 泄漏），至多 $K$ 次 ICP 在任务级 Worker 进程内复用查询件 `igl.AABB` 树顺序执行（受 `compare_job_timeout` 管控，不逐次起进程）；任务队列收口为 PostgreSQL `FOR UPDATE SKIP LOCKED` + 常驻 Python Worker 池（首期不引入 Redis/Celery）。
- **版本化特征隔离（S5-4）**：独立建表 `model_features(model_id, feature_version, ...)`（`UNIQUE(model_id, feature_version)`）配全局 `active_feature_version` 指针；升级时后台全库重提取并在切换前对窗口期内新入库模型做增量查漏补齐，100% 就绪后再原子切换，杜绝新旧版本混算。
- **其余补强**：客户端对比采用混合同步模式（限时等待 + 超时转 `202` 轮询）与有界队列（满额直接返回 `503 QUEUE_FULL`）；首期不跨企业共享底层几何缓存；阶段 1 补齐预登记正例集、找回率门槛与性能目标签认。

**顺序**　按单人模块依赖顺序推进：阶段 1 冻结前端框架（Vue 3 / React）与唯一首期部署目标（Linux Docker / Windows Server），并行搭建 FastAPI + PostgreSQL + Alembic + `SKIP LOCKED` Worker 骨架并运行客户样本盘点脚本冻结超时/正例参数 → 阶段 2 OCCT/ICP 两层引擎与 `model_features` 版本化内核 → 阶段 3 多企业隔离、HMAC+`auth_version` 鉴权、五态审核台账与四态并发配额（在 PostgreSQL 上完成并发压测）→ 阶段 4 Three.js 工作台、客户端混合同步双 API 与六大验收矩阵。

**未决假设（阶段 1 实测冻结）**

- 客户真实 STEP 上的单件 OCCT 解析耗时、单次 `igl` ICP 耗时及 AP242 语义 PMI / 材料填写率，待阶段 1 实测后冻结 `K`、`compare_job_timeout`、`reaper_ttl` 与 `sync_wait_timeout`。
- Top-5 找回率（占位建议 `>= 80%`）与同步对比响应（占位建议 `P95 <= 30s`）待阶段 1 确认客户 20–30 组预登记正例集并在阶段 2 出口实测基线后签认。

**更新基线**　[详细开发设计文档](../Docs/STEP模型相似度对比与检索系统详细开发设计文档.md) · [详细开发计划](../Docs/STEP模型相似度对比与检索系统详细开发计划.md) · [当前待推进](../.claude/Plan.md)

**收口归档**　[采纳提案](STEP-SIM-005/PROPOSAL.md) · [终审及历轮审核](STEP-SIM-005/REVIEW.md) · [收口状态](STEP-SIM-005/STATUS.md)

## STEP-SIM-006（2026-12-03）对比任务精排性能与大库扩展：D5 配准提速、镜像诊断条件触发与剪枝下限

**状态**　ADOPTED。Gemini 第 2 轮独立复审收敛，用户已明确确认采纳收口。

**决定**　基于本机 `Deploy/venv` 实测（单候选 `align_surfaces` 约 3 s，其中 `igl.AABB.squared_distance` 占 85–88%，Python 侧约 0.37–0.49 s，单次调用开销仅 0.022 s，Windows `spawn` 约 1.21 s），在不削弱安全门禁与 `exact_pruned` 无漏检底线的前提下，分三档推进精排提速、检索下限与大库压测：

- **第 2 档 P2-a（镜像诊断条件触发，优先实施）**：仅使用 `v1.0.0` 现成且与跨 CAD 曲面类型无关的等距不变量（`d2_volume.volume_mm3`、`d4_surface.total_area_mm2`、`d6_obb.dims_sorted_mm`），严格要求双方均为闭合实体（`volume_available == True`、`is_open_shell == False`）且字段齐全为正才「可比较」；右手系有合格姿态时必跑镜像诊断，无合格姿态且任一方不可比较时保守必跑，仅当双方可比较且任一不变量相对差超容差（初值 `0.20`；实施时注意简并主轴下 OBB 边长 $29.3\%$ 边界的放宽保护）时跳过，置 `review_reason = "ALIGNMENT_FAILED"`；保持 `mirror_diagnostic: dict | None` 不变，新增不落库诊断键 `mirror_skip_reason`。
- **第 1 档 P1-a（活跃初值批量与 Python 侧等价向量化）**：每轮维护 `_STOP_MM` 早停活跃初值掩码；合并活跃初值前/反向 `closest` 与 `_fit_rms` 查询且单次保持 `< 10000` 点（不触发 `libigl` 隐式多线程）；批量求解采用 `np.linalg.svd(full_matrices=False)` 按 `s > 1e-8 * s_max` 定秩（与 `lstsq(rcond=1e-8)` 等价，不用条件数平方的 6×6 法方程），旋转改批量 Rodrigues，姿态角改 $\operatorname{atan2}(\tfrac12\lVert\operatorname{vee}(R - R^{\mathsf T})\rVert, \tfrac12(\operatorname{tr}R - 1))$ 保障小角度精度。预计 P2-a + P1-a 后 600 面级不相似候选约 `1.4–1.7 s/件`，跑满 $K=50$ 走 `STEP-SIM-005` 混合同步 `202` 轮询。
- **移出 P2-b 并前置简并对称红线**：两段式初值筛选在主惯性矩简并的 $C_2$ 对称件上可能漏掉第二合格姿态，本话题不实施（后续重提须另立话题并以主轴简并保护为前提）；第 1 步即在 `tests/test_alignment_d5.py` 增补简并 $C_2$ 对称方形法兰旋转单测作为 D5 改动红线。若后续仍需大幅提速，另立话题评估等价并行，不回到 P2-b。
- **第 3 档 P3-a（可选可靠榜最低分 `min_reliable_score`）**：规则新增 `min_reliable_score: float | None = None`（`0–100`，默认关闭，随 `similarity_rules.missing_policy_json` 存储且为 `None` 时省略该键保障旧代码回滚兼容）；启用后可靠榜定义为「通过安全门禁且 `similarity_score >= min_reliable_score` 的前 `top_n` 名」；精排前按严格 `<` 精确剪枝（`model_id` 同分规则仅用于榜单下限），精排后通过门禁但 `card.total() < min_reliable_score` 与精排前剪除项统一计入 `below_min_score`（不进可靠榜与待复核）；`D5=0` 时同样精确淘汰低于下限候选；保持 `compare_jobs.termination` 三值约束不变，新增可空列 `compare_jobs.below_min_score_count`（配可回滚 Alembic 迁移）；规则页补充「启用后低分镜像件不进待复核」固定提示，并在验收分母中增设第 5 类归因 `below_min_score`，同步更新《详细开发设计文档》第 3.4/7.1 节与《评判逻辑与判断标准说明》第 4.2/4.3 节。
- **第 3 档 P3-b（大库应用层与粗排规模压测）**：先用 3,000 / 30,000 件合成特征压测 `ranking.json` 跨进程序列化、主进程粗排（评估 FastAPI 线程 GIL 对 API 延迟的影响）与子进程裁剪载荷对比、以及 `needs_review` 全量落库与轮询响应体积；超同步预算 20% 或前端承载上限时另立话题治理，数据库硬过滤（PostgreSQL 列/JSONB 表达式索引，不引入 pgvector）排在应用层治理之后。
- **超时与明确不做**：完成 P2-a、P1-a 复测后再统一 `config.py` 与设计文档 `compare_job_timeout`、`reaper_ttl`、$K$ 规划值（之前保持 `300 s` / `391 s`）；明确不做配准失败分充当下限、点开结果按需算 D5、本话题内并行、缓存候选 AABB 树及改动冻结 `Demo/`。

**顺序**　六步依次经 CRDocs 独立审查推进：1) 基准脚本（真实 `d6_obb` 分段计时）与简并 $C_2$ 对称单测红线 → 2) P2-a 镜像诊断条件触发 → 3) P1-a 活跃初值批量与向量化 → 4) 复测并裁决（是否另立等价并行话题）→ 5) P3-a `min_reliable_score`、迁移、规则页提示、第 5 类找回归因与文档同步 → 6) 统一超时参数与 P3-b 3,000 / 30,000 件大库压测。

**未决假设**

- P1-a 在真实 `d6_obb` 下的实际提速、P2-a 在真实 B-Rep 特征下的实际跳过比例、现行算法能否通过简并 $C_2$ 对称单测，以及 OCCT 解析/`spawn`/序列化分段耗时，待第 1 步基准脚本与单测实测。
- P2-a 容差 `0.20` 覆盖跨 CAD 重导出左右件的能力、客户件面数与主惯性矩近似简并对称件占比、`min_reliable_score` 默认值及同步 P95 按「触发剪枝」与「跑满 $K$」分口径考核，待阶段 1 客户样本盘点签认。
- 3,000 / 30,000 件规模下 `ranking.json`、主进程粗排 GIL 延迟影响与 `needs_review` 落库规模，待第 6 步合成特征压测；`libigl` Python 绑定查询时是否释放 GIL，待另立等价并行话题时实测。

**说明与实施计划**　[精排性能与大库扩展方案说明](../Docs/STEP模型对比精排性能与大库扩展方案说明.md) · [精排性能与大库扩展详细优化计划](../Docs/STEP模型对比精排性能与大库扩展详细优化计划.md) · [当前待推进](../.claude/Plan.md)

**收口归档**　[采纳提案](STEP-SIM-006/PROPOSAL.md) · [终审及历轮审核](STEP-SIM-006/REVIEW.md) · [收口状态](STEP-SIM-006/STATUS.md)
