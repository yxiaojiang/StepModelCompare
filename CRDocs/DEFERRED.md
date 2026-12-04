# 有效延期项与跨阶段验收清单

> 本文件只保留当前仍然有效的延期项（P2 建议、依赖真实客户样本或生产部署环境的验证项）。已关闭项随对应任务归档。

## 环境与真实样本依赖项（阶段 1 / 阶段 4 核销）

1. **`PLAT-DEF-001`（OPEN｜客户真实 STEP 样本实测）**
   - **原因**：工作区目前仅有 `Demo/` 自制演示样例，尚无客户 20–50 件真实 `.stp` 历史文件。
   - **验收条件**：客户样本到位后运行阶段 1 盘点脚本，实测 AP203/214 vs AP242 分布、语义 PMI 可读率、材料填写率、单/多闭合实体与开壳占比、单件 OCCT 与单次 `igl` ICP 耗时，并冻结 `K`、`compare_job_timeout`、`reaper_ttl`、`sync_wait_timeout` 与 20–30 组预登记正例集。
2. **`PLAT-DEF-002`（OPEN｜目标环境 PostgreSQL 整机并发与行锁压测）**
   - **已有证据**：STEP-PLAT-005 已在本机 PostgreSQL 18.7 独立验证队列抢占、10 路并发配额事务与迟到拦截，见 [独立审核](archive/2026-11-28_STEP-PLAT-005_鉴权隔离与试用配额/REVIEW.md)。
   - **剩余验收条件**：目标部署环境联通上传、异步调度、回收和 HTTP 结果交付，验证并发消费、有效/损坏件混合 10 路、迟到结果拦截以及多进程鉴权限流。
3. **`PLAT-DEF-003`（OPEN｜目标部署环境实测）**
   - **原因**：阶段 1 尚未获取客户服务器清单并冻结唯一首期部署目标（Linux Docker 或 Windows Server）。
   - **验收条件**：在冻结的目标环境完成 OCCT 子进程内存限制（Linux `RLIMIT_AS`/cgroup 或 Windows Job Object）、HTTPS 凭证禁入 URL、以及整机六大验收矩阵实测。工作台还需核对目标浏览器/GPU 的 WebGL 表现、查询原件与 GLB 的保留期、容量告警及孤立文件处置。

## STEP-PLAT-003 非阻断跟踪项

- **`PLAT-003-P2-2`（OPEN｜闭合体混含游离自由面）** 客户样本出现该结构时验证并补足 D2 体积口径。
- **`PLAT-003-P2-3`（OPEN｜切换持锁扫盘与孤立目录回收）** 通过 `PLAT-DEF-003` 验证目标存储卷上的大库切换等待与回收。
- [仍开放项的原始审核](archive/2026-11-27_STEP-PLAT-003_特征提取与版本化存储/REVIEW.md)

## STEP-PLAT-004 非阻断跟踪项

- **`PLAT-004-P2-1`（OPEN｜D1 名称编辑距离词典序首项敏感性）** 客户真实样本实测 D1 区分度时，评估带数字或日期前缀的原件名是否拉低编辑分，以及是否优先使用 `product_names`。见 [STEP-PLAT-004 独立审核](archive/2026-11-28_STEP-PLAT-004_D5精排与动态评分剪枝/REVIEW.md)。

## STEP-PLAT-005 非阻断跟踪项

- **`PLAT-005-P2-2`（OPEN｜多进程共享限流与可信代理真实 IP）** 随 `PLAT-DEF-002/003` 在目标环境验证可信代理透传、防伪造及跨进程限流。
- [原始审核](archive/2026-11-28_STEP-PLAT-005_鉴权隔离与试用配额/REVIEW.md)

## STEP-PLAT-006 非阻断跟踪项

- **`PLAT-006-P2-1`（OPEN｜表单鉴权前置防大包与 Starlette 私有属性兼容）** 本机 Nginx 模板已实现无 Authorization 表单体积、频率、并发及读取间隔限制。冻结部署环境后实测这些限制与外层代理协同（随 `PLAT-DEF-003`）。升级 Starlette/FastAPI 时回归校验 `uploads.py:65` 异常文件清理兼容。见 [STEP-PLAT-006 独立审核](archive/2026-11-28_STEP-PLAT-006_五态入库与对比调度/REVIEW.md)。

## STEP-PLAT-010 非阻断跟踪项

- **`PLAT-010-P2-1`（OPEN｜客户端 SDK 轮询遇到非 `200/202` 错误或中断时未输出 `job_id`）** `Platform/client_sdk/example.py:70,85-86` 与 `Platform/client_sdk/example.ps1:110,123` 在超时分支保留了任务编号，但提交返回与轮询失败异常未附带 `job_id`；后续维护时补充输出即可，不阻断当前切片闭环。见 [STEP-PLAT-010 独立审核](archive/2026-11-28_STEP-PLAT-010_客户端SDK与本地仿真部署/REVIEW.md)。

## STEP-PLAT-012 非阻断跟踪项

- **`PLAT-012-P2-1`（DEFERRED｜工作台顶部工程边界提示条移除后的基线口径对齐）** `STEP-PLAT-012` 按用户最新明确指令移除工作台顶部 `.boundary` 提示条；后续对客正式交付前，确认是否在结果区/视口页脚以轻量文案保留免责声明，或同步修订 `PlanDocs/DECISIONS.md` 与 `STEP-SIM-004` 基线口径。见 [STEP-PLAT-012 第 1 轮独立审核](archive/2026-12-03_STEP-PLAT-012_台账与标签页交互调整/REVIEW.md)。

## STEP-SIM-006 大库治理跟踪项

- **`SIM-006-P3B-FOLLOWUP`（OPEN｜大库应用层治理）** 30,000 件默认规则粗排超过 5 秒治理门槛。仅 D3 缺项时，一次发布 30,000 条待复核记录，轮询约 31.04 MB，Edge 展开耗时 7.84 秒。Step 6 已独立审核通过，待另立话题，先减少应用层粗排与待复核响应的放大，并用相同夹具复验结果等价、耗时和浏览器交互。后续根据复测结果再评估 PostgreSQL 列或 JSONB 表达式索引硬过滤。[压测记录](archive/2026-12-04_STEP-SIM-006-Step6_超时参数统一与大库压测/IMPLEMENTATION.md#治理门槛判断)
