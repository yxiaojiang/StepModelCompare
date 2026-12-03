# 当前执行交接记录

## STEP-PLAT-016 第 1 轮 · 企业下拉选项对齐修复（2026-12-03）

- **复现** 在本机 Edge 打开管理后台的所属企业选择器。修复前，全局 `select option` 的 `justify-content: space-between` 将勾选标记、标签和徽标作为间距分配的项目。三行文字起点分别约为 460、414、346 px，与用户图一一致。
- **修复** `Platform/frontend/src/glass.css` 恢复原生选项行布局。企业标签统一从左侧起排，仅正数徽标用自动边距靠右。企业菜单宽度跟随控件，长名称省略并保留徽标空间。`Platform/frontend/src/PlatformControls.jsx` 仍使用原生 `select`，以 `selectedcontent` 展示已选企业名称，在展开菜单显示计数。0 和缺省均无数字，原生回退使用带空格的选项文本。
- **范围** 模型台账筛选、管理员直传和邀请码复用同一个企业选择器。本轮修复展示与原生交互，继续使用 STEP-PLAT-015 实现的接口和刷新逻辑。

### 验证

- `npm.cmd --prefix Platform/frontend test` 通过 8 项，`npm.cmd --prefix Platform/frontend run build` 成功。Vite 保留既有的主包体积提示。
- 在 `Platform/frontend` 运行 `node.exe D:/UserTemp/step-plat-016-browser-a4683332619b4ba2b4e86b7b3c552ea1/browser-qa.cjs fixed`，Edge 158 生产构建预览通过。用 `browser-dev-qa.cjs fixed` 和 `browser-deploy-qa.cjs fixed` 分别验证 Vite 开发模式及本机 Nginx 上的部署版本。模拟 API 覆盖三处企业选择器、普通状态下拉、正数/0/缺省、鼠标选值、键盘导航、折叠态隐藏徽标、表单值及 390 px 窄屏长名称。三处标签起点一致，徽标右边距一致。
- 修复截图来自本机部署页面，见 `D:/UserTemp/step-plat-016-browser-a4683332619b4ba2b4e86b7b3c552ea1/after.png` 和同目录 `narrow.png`。本机 `Deploy/frontend` 已同步，Nginx 返回入口与 4 个资源文件均为 HTTP 200，响应字节的 SHA-256 与构建产物一致。
- `git diff --check` 通过。扫描 87 个手写源码文件，最长 831 行。冻结 `Demo/` 零改动。设计扫描仅提示既有的全局动效曲线。

### 验证边界

- 浏览器场景使用 Edge 与模拟 API；原生回退通过 Edge 中切回系统选择器外观并校验选项文本与表单值。目标 Safari 和 Firefox 的系统菜单外观、客户真实 STEP 及目标部署环境继续按 [延期项](DEFERRED.md) 验收。

## 同轮补充 · 企业切换动效与滚动稳定性

- **复现** Edge 窗口 1848×913 下，暂缓企业统计和台账响应时，旧版角标被卸载，数字显示为破折号，台账表格被移除，文档高度从 1724 像素短暂降为 1086 像素。
- **统计显示** `Administration.jsx` 以同令牌最近一次成功的范围和统计继续渲染。收到目标范围统计后，同步切换范围名称和数字，过时响应由原请求取消机制拦截。新范围请求失败时保留原范围及数字，并显示现有重试入口。
- **滚动与动效** `ModelLedger.jsx` 在管理员台账筛选请求期间保留表格原高度，等待期间不显示其他筛选范围的旧行。`shell.css` 为管理视图保留浏览器滚动条槽位，待审徽标颜色留在外层。`PlatformControls.jsx` 和 `ledger.css` 复用数字轨道，以 `1s cubic-bezier(0.25, 0.7, 0.35, 1)` 让变化的数字由下向上滚动，并遵循系统减少动态效果设置。
- **实测** 前端 8 项单测、生产构建、源码行数门禁（87 个文件，最长 831 行）和 `git diff --check` 通过。冻结 `Demo/` 零改动。
- **浏览器证据** `node.exe D:/UserTemp/step-plat-016-motion-2d9478e527584a8e94a4a4b08d820cf4/motion-qa.cjs fixed` 在 Edge 158 对本机部署的普通和减少动态效果两种设置通过。模拟 API 覆盖待请求时标签、卡片和滚动几何保持，非零滚动位置，空结果，较早响应迟到，503 后重试，常规模式 5 条 1000 ms 数字轨道及缩减模式 0 条。两套报告和逐帧截图在脚本同目录的 `no-preference` 和 `reduce` 下。原企业下拉的三个入口、窄屏、键盘及回退场景再次通过。
- **部署与边界** 本机 `Deploy/frontend` 已更新，Nginx 返回首页与 4 个资源文件均为 HTTP 200，响应 SHA-256 与构建产物一致。浏览器检查使用模拟 API，滚动条稳定性依据文档高度、滚动位置和视口几何。目标环境仍按 [延期项](DEFERRED.md) 验收。
