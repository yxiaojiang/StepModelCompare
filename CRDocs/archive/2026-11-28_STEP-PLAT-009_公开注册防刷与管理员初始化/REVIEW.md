# 独立代码审核记录

> 本文件只保留当前任务最近 3 轮独立审核与整改交接。[归档与交接规则](../../README.md) · [上一任务 STEP-PLAT-008 归档](../../archive/2026-11-28_STEP-PLAT-008_可视化管理后台/REVIEW.md)

## 第 1 轮独立审核 — STEP-PLAT-009（2026-11-28）

- **审核结论**：`APPROVED`（0 个 P0，0 个 P1，0 个新增 P2）
- **审核基线与范围**：分支 `feat/platform-v1`，差异基线 `7e0580e`，覆盖本轮全部已跟踪改动与 `Platform/` 下未跟踪新增源码（后端迁移 `alembic/versions/0004_registration_settings.py`、`app/{api,cli,config,http_security,main,registration_api}.py`、`app/auth/{captcha,registration,service}.py`、`app/db/models.py`、`app/repository/{compare_history,quota,rules}.py`、`tests/{test_registration_captcha,test_workflow_api}.py`；前端 `src/{Administration,PlatformControls,Registration,Workbench}.jsx`、`src/{api,api.test}.js`、`src/platform.css`）。已排除不属于本轮的 `.claude/Rules.md` 与 `Tools/`。审核者未修改业务代码，未提交 Git，未改动 `Demo/`。

### 重点复核结论

1. **持久化注册开关、慢哈希竞态与迁移回滚（通过）**
   - **默认关闭与权限**：`0004_registration_settings.py:12-25` 创建单例表 `registration_settings`（`id = 1` 约束）并初始化 `public_registration_enabled = False`，与 `db/models.py:22-29` 的 `RegistrationSettings` 元数据一致；`GET /api/v1/auth/registration-status` 匿名只读且加 `Cache-Control: no-store`，`PATCH /api/v1/admin/settings/registration` 强制依赖 `require_admin` 与 `StrictBool`（`registration_api.py:24-48`），未登录返 `401`，非管理员返 `403`，非布尔值返 `422`。
   - **变更与审计同事务、慢哈希期间关闭拦截**：`registration.py:21-40` 的 `set_registration` 在 `with engine.begin()` 事务内对设置行加 `FOR UPDATE` 排他锁并实时复核管理员状态，仅在实际变更时更新开关并同事务写入 `PUBLIC_REGISTRATION_ENABLED` / `PUBLIC_REGISTRATION_DISABLED` 审计。`service.py:155-168` 的 `_register` 在事务外完成 Argon2id 慢哈希，落库事务内先调用 `registration_enabled(connection, lock=True)` 对设置行加共享锁（`FOR SHARE`）复查开关；若慢哈希期间管理员关闭开关，注册事务在锁释放后立即读到 `False` 并抛出 `RegistrationDisabled` 返回 `403`，无账号与审计落库（已由 `test_registration_rechecks_switch_before_committing` 实测）。
   - **迁移回滚安全**：`0004_registration_settings.py:23-25` 仅删除 `registration_settings` 表，不触碰 `users` 与 `audit_logs`；已由 `test_registration_settings_migration_rolls_back` 验证回滚后账号完整保留、重新升级后开关恢复默认关闭。
2. **本地 SVG 验证码、双 IP 限流与全链路脱敏（通过）**
   - **独立 IP 限流**：`main.py:55-56` 与 `registration_api.py:50-82` 为 `GET /auth/registration-captcha`（默认 20 次/窗口）与 `POST /auth/register`（默认 5 次/窗口）分别配置独立进程内 `AuthRateLimiter`，按 `ip:{ip}` 限流，超限返回 `429`。
   - **HMAC、TTL、容量与并发一次性核销**：`captcha.py:30-76` 使用进程内 32 字节随机键计算 HMAC-SHA256 令牌与答案摘要，以 `OrderedDict` + `Lock` 维护有界容量和固定 TTL（签发时淘汰过期与最旧条目）。`consume` 先正则与 `hmac.compare_digest` 校验令牌签名，再持锁原子 `pop`（无论答案对错或并发竞争均仅核销一次，防重放），随后校验过期与答案摘要。
   - **零明文泄露**：`_draw_svg`（`captcha.py:79-113`）将 5 位去混淆字形转为随机旋转/缩放/抖动并打散合并的单一 `<path>`，无 `<text>` 文本节点；前端 `Registration.jsx:72` 通过 `<img src="data:image/svg+xml,...">` 渲染，杜绝 SVG 脚本执行。`RegistrationInput` 设 `extra="forbid", hide_input_in_errors=True` 且敏感字段均用 `SecretStr`；错误响应固定为 `CAPTCHA_INVALID` / `REGISTRATION_INVALID` / `INVALID_REQUEST`；`http_security.py:10-19` 已将 `captcha_answer`、`token`、`password` 纳入 URL 拦截与日志脱敏。
   - **验证边界**：本轮验证码存储与 IP 限流均为应用单进程边界；目标环境多进程共享限流、可信代理真实 IP 透传及验证码对抗识别强度仍属目标部署环境待验证项（由 [`DEFERRED.md`](../../DEFERRED.md) `PLAT-005-P2-2` / `PLAT-DEF-002/003` 持续跟踪）。
3. **试用注册 → 五次对比 → 邀请码升级全闭环（通过）**
   - `config.py:12` 统一定义 `TRIAL_LIMIT = 5`，贯穿 `quota.py:82`、`compare_history.py` 与 `registration_api.py:72`。新注册账号初始为 `TRIAL_USER`（`is_trial=True, used_count=0, in_flight_count=0`）并同事务记 `TRIAL_USER_REGISTERED` 审计。
   - 经真实 PostgreSQL 18.7 + ASGI + Worker 实测（`test_new_trial_uses_five_compares_then_binds_invite`），新注册试用账号可完成 5 次真实对比，第 6 次被拒绝（`403 TRIAL_QUOTA_EXCEEDED`），绑定邀请码后升级为 `ENT_USER` 且旧 Bearer 令牌立即返回 `401`。
4. **`init-admin` CLI 创建、提权、幂等与默认规则事务（通过）**
   - **输入与输出脱敏**：`cli.py:17-67` 禁止命令行 `--password` 参数（`allow_abbrev=False`），覆盖 `_Parser.error` 丢弃可能含秘密的参数错误信息并以退出码 `2` 输出固定文案；仅支持 `STEP_PLATFORM_ADMIN_PASSWORD` 环境变量或 `getpass`（且将 `GetPassWarning` 升为错误防止无回显保护时泄漏）；成功与失败均只输出固定中文文案。
   - **提权与幂等事务**：`service.py:117-153` 的 `initialize_admin` 在 PostgreSQL 上获取事务级咨询锁 `781_340_023`，单事务内完成创建/提权、`ADMIN_INITIALIZED` 审计与可选默认全局规则初始化。创建前使用 `begin_nested()` 兜底并发同名公开注册；提升既有非管理员时递增 `auth_version`、替换密码哈希、清空锁定与企业归属，使旧密码和旧令牌立即失效；重跑既有 `SYS_ADMIN` 返回 `"existing"`，保留原凭证且不重复记审计。
   - **默认规则并发安全**：`rules.py:69-87` 的 `ensure_default_global_rule` 复用与 `activate_rule` 相同的咨询锁 `781_340_022`，仅在无生效全局规则时同事务创建并激活默认全局规则（锁序 `781_340_023 → User → 781_340_022`，无死锁风险）。

### 分级问题清单

- **P0（阻断）**：无
- **P1（阻断）**：无
- **P2（非阻断建议）**：无新增

### 独立验证结果与证据边界

审核者于 2026-11-28 在 Windows 环境（Python 3.13 虚拟环境 `step-plat-001-venv`、Node.js v24.18.0 / npm 11.16.0、本机独立临时 PostgreSQL 18.7 端口 `56441`，测毕即停库清理）独立执行以下验证：

- **本机真实 PostgreSQL 18.7 + ASGI 后端全量测试**：
  - `SHOW server_version` 返回 `18.7`；`python -m pip check` 通过；`python -m compileall -q Platform/backend` 通过。
  - `python -m unittest discover -s Platform/backend/tests -v`：**76/76 通过**（耗时 `169.759s`，0 跳过、0 失败），含全部 7 项新增测试及 Alembic 元数据一致性检查（`No new upgrade operations detected.`）。
- **独立 CLI 子进程复核（同一临时 PostgreSQL 18.7）**：
  - `python -m alembic -c Platform/backend/alembic.ini upgrade head` 成功；
  - `python -m app.cli init-admin --username review-root --activate-default-rule` 退出码 `0`（输出 `系统管理员已创建。`，未回显环境变量密码）；
  - 重复执行相同命令退出码 `0`（输出 `系统管理员已存在。`）；
  - 误传 `--password leaked-secret-value` 退出码 `2`（输出固定文案 `命令参数无效，请参阅 --help。`，未回显 `leaked-secret-value`）；
  - 提权后旧密码与旧令牌 `401` 失效由 `test_cli_init_admin_idempotent_promotes_and_redacts` 真实子进程实测通过。
- **前端测试与生产构建**：
  - `npm.cmd test --prefix Platform/frontend`：**7/7 通过**（`151.60ms`）；
  - `npm.cmd run build --prefix Platform/frontend`：Vite 8.4.0 构建成功（`262ms`）。
- **工程门禁**：
  - `git diff --check` 退出码 `0`；`git diff --exit-code demo-v0.3.1 -- Demo/` 退出码 `0`（`Demo/` 严格冻结）。
  - 手写源码统计（排除 `node_modules`/`dist`/`.venv`/`__pycache__`/`alembic/versions`）：共 77 个文件，全工程最长 731 行（`tests/test_workflow_api.py`），生产源码最长 381 行（`app/workflow_api.py`），前端最长 344 行（`src/workbench.css`），均远低于 1000/1500 行门禁；全中文注释与零新增重型依赖合规。
- **未验证边界**：
  - 本轮独立审核未亲自启动实时浏览器做点击冒烟（执行者已在本地生产构建预览下完成开关状态与 SVG 刷新冒烟）。
  - 单进程限流/验证码与目标环境多进程反向代理透传真实 IP、验证码抗自动化识别强度、客户真实 STEP 样本与目标部署环境整机压测，继续由 [`DEFERRED.md`](../../DEFERRED.md) 跟踪。
