# 当前待推进工作（1–3 项）

完整阶段计划见 [详细开发计划](../Docs/STEP模型相似度对比与检索系统详细开发计划.md)。本地全链路切片已归档。`feat/platform-v1` 已合并至 `main` 并保留，当前开发分支 `apple-ui`，`Demo/` 冻结。

1. **前端 Apple Liquid Glass UI 升级（`apple-ui` 分支）**
   - 依据定稿原型 [apple-a1-liquid-glass.html](../Docs/ui-prototypes/apple-a1-liquid-glass.html)，将 `Platform/frontend/src/` 升级为 Apple Liquid Glass 风格（含滑动胶囊 Tab 动效、液态玻璃账户菜单与下拉控件、苹果风格字体栈及 120% 舒展比例），保持工程边界固定提示及全部业务接口不变，通过前端构建与单测并走 CRDocs 闭环。
2. **阶段 1 客户样本盘点与契约签认**
   - 获取客户 20–50 件真实 STEP 和服务器清单，运行盘点脚本，签认规则、超时与容量、正例集、验收门槛及唯一首期部署目标（Linux Docker / Windows Server）。
3. **阶段 4 目标环境联调验收与对客收尾**
   - 阶段 1 冻结后落实 HTTPS、真实 IP、跨进程限流、OCCT 内存熔断、存储保留期和目标浏览器/GPU，运行六大验收矩阵并跟踪 [有效延期项](../CRDocs/DEFERRED.md)；发客前在桌面 Excel 复查 [报价单](../Docs/STEP模型相似度对比与检索系统开发报价单.xlsx) 版式并确认 Demo 17:24 修复包是否仍需演示。
