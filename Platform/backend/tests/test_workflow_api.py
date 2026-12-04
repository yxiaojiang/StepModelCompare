"""复测阶段 3 上传、审核、规则、对比 API 和常驻调度。真实 PostgreSQL 用独立测试 schema 与 Demo 夹具。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from time import monotonic, sleep
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.engine import make_url

from app.auth.service import AuthService
from app.auth.captcha import RegistrationCaptcha
from app.config import Settings
from app.db.models import (
    AuditLog, CompareJob, CompareResult, FeatureCatalog, Model, ModelFeature, RegistrationSettings,
    SimilarityRule, TrialReservation, User,
)
from app.db.query_storage import lock_query_storage
from app.db.session import build_engine
from app.enterprise import EnterpriseService
from app.main import create_app

_PG = os.environ.get("STEP_PLATFORM_TEST_POSTGRES_URL")
_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
_DEMO = Path(__file__).resolve().parents[3] / "Demo/samples/rehearsal/queries/SHOW-POSE-INCH.step"


@unittest.skipUnless(_PG, "未配置 PostgreSQL 测试地址")
class WorkflowTests(unittest.TestCase):
    """对 PostgreSQL 与 ASGI 生命周期运行端到端验证，每例隔离文件和数据库对象。"""

    def setUp(self):
        """建立迁移完毕的独立测试库作用域与四种账号，资源随用例关闭。"""
        base = make_url(_PG)
        self.assertEqual(base.drivername, "postgresql+psycopg")
        server = build_engine(Settings(database_url=_PG))
        self.addCleanup(server.dispose)
        schema = f"workflow_{uuid4().hex}"
        with server.begin() as connection:
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
        self.addCleanup(self._drop, server, schema)
        url = base.update_query_dict({"options": f"-csearch_path={schema} -cstatement_timeout=5000"})
        self.url = url.render_as_string(hide_password=False)
        self.engine = build_engine(Settings(database_url=self.url))
        self.addCleanup(self.engine.dispose)
        migration = Config(str(_INI))
        with self.engine.begin() as connection:
            migration.attributes["connection"] = connection
            command.upgrade(migration, "head")
        self.vault = Path(self.enterContext(TemporaryDirectory()))
        auth = AuthService(self.engine, "p" * 32)
        admin = auth.register("admin", "test-admin-password")
        auth.set_role_or_enterprise(admin.user_id, role="SYS_ADMIN", enterprise_id=None)
        self.admin = ("admin", "test-admin-password")
        self.teams = [
            EnterpriseService(self.engine).create_enterprise(f"企业 {index}", f"test-{index}") for index in range(2)
        ]
        self.members = []
        for index, team in enumerate(self.teams):
            name = f"user-{index}"
            identity = auth.register(name, "test-user-password")
            auth.set_role_or_enterprise(identity.user_id, role="ENT_USER", enterprise_id=team)
            self.members.append((name, "test-user-password"))
        self.trial = ("trial", "test-trial-password")
        self.trial_id = auth.register(*self.trial).user_id
        self.env = {
            "STEP_PLATFORM_DATABASE_URL": self.url, "STEP_PLATFORM_MODEL_VAULT": str(self.vault),
            "STEP_PLATFORM_AUTH_PEPPER": "p" * 32, "STEP_PLATFORM_JWT_SECRET": "s" * 32,
            "STEP_PLATFORM_QUEUE_POLL_SECONDS": "0.05", "STEP_PLATFORM_REAPER_INTERVAL_SECONDS": "0.1",
            "STEP_PLATFORM_AUTH_RATE_LIMIT_MAX_ATTEMPTS": "60", "STEP_PLATFORM_RUN_QUEUE_WORKERS": "true",
            "STEP_PLATFORM_UPLOAD_MAX_ATTEMPTS": "60",
        }

    @staticmethod
    def _drop(server, schema):
        with server.begin() as connection:
            connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")

    def test_query_retention_preserves_active_files_and_respects_registration_lock(self):
        """使用真实 PostgreSQL 和 CLI 复测干跑、保留期、登记互斥和重复清理。"""
        folder = self.vault / "queries" / f"user-{self.trial_id}"
        folder.mkdir(parents=True)
        with self.engine.begin() as connection:
            now = connection.execute(select(func.clock_timestamp())).scalar_one()
            old = now - timedelta(days=3)
            for index, state in enumerate(("DONE", "FAILED", "RUNNING", "QUEUED", "DONE", None), start=1):
                source = folder / f"{index:032x}.step"
                for path in (source, source.with_suffix(".glb")):
                    path.write_bytes(b"fixture")
                    os.utime(path, (old.timestamp(), old.timestamp()))
                if state is not None:
                    finished = old if index in (1, 2) else now if index == 5 else None
                    connection.execute(CompareJob.__table__.insert().values(
                        user_id=self.trial_id, source="WEB", query_filename=source.name, query_md5="0" * 32,
                        query_storage_path=source.relative_to(self.vault).as_posix(), rule_version_snapshot={},
                        status=state, created_at=old, finished_at=finished,
                    ))
        library = self.vault / "models" / f"{7:032x}.step"
        library.parent.mkdir()
        library.write_bytes(b"fixture")
        os.utime(library, (old.timestamp(), old.timestamp()))
        script = _INI.parent.parent / "deploy" / "cleanup_queries.py"
        env = {**os.environ, **self.env, "PYTHONPATH": str(_INI.parent), "PYTHONUTF8": "1"}

        def run(*flags):
            return subprocess.check_output(
                [sys.executable, str(script), "--retention-days", "1", *flags],
                env=env, encoding="utf-8", timeout=15,
            )

        with self.engine.begin() as connection:
            lock_query_storage(connection, writer=True)
            self.assertIn("跳过 12 个文件", run("--apply"))
            self.assertEqual(len(list(folder.iterdir())), 12)
        self.assertIn("可删除 6 个文件", run())
        self.assertEqual(len(list(folder.iterdir())), 12)
        self.assertIn("已删除 6 个文件", run("--apply"))
        self.assertEqual({path.stem for path in folder.iterdir()}, {f"{number:032x}" for number in (3, 4, 5)})
        self.assertTrue(library.is_file())
        self.assertIn("已删除 0 个文件", run("--apply"))

    def _rule(self, client, name, dimension, enterprise=None, **settings):
        response = client.post("/api/v1/admin/rules", auth=self.admin, json={
            "name": name, "enterprise_id": enterprise,
            "rule": {"weights": {f"D{index}": 100 if index == dimension else 0 for index in range(1, 8)}, **settings},
        })
        self.assertEqual(response.status_code, 201, response.text)
        rule = response.json()
        active = client.post(f"/api/v1/admin/rules/{rule['rule_id']}/activate", auth=self.admin)
        self.assertEqual(active.status_code, 200, active.text)
        return rule

    def _ingest(self, client, payload, *, name="part.step", user=0, status=202):
        response = client.post("/api/v1/client/models/batch-upload", auth=self.members[user],
                               files={"files[]": (name, payload)}, params={"enterprise_id": self.teams[1 - user]})
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def _model_state(self, model, target):
        until = monotonic() + 25
        seen = None
        while monotonic() < until:
            with self.engine.connect() as connection:
                seen = connection.execute(select(Model.status).where(Model.id == model)).scalar_one()
            if seen == target:
                return
            if seen in {"REJECTED", "PARSE_FAILED", "APPROVED"}:
                break
            sleep(0.05)
        self.fail(f"模型没有进入 {target}，最终观察到 {seen}")

    def _poll(self, client, url, actor=None, *, headers=None):
        until = monotonic() + 45
        while monotonic() < until:
            response = client.get(url, auth=actor, headers=headers)
            if response.status_code != 202:
                return response
            sleep(0.05)
        self.fail("轮询超时")

    def test_public_registration_switch_captcha_and_ip_limits(self):
        """核对开关权限与持久化，验证验证码错误、篡改、过期、重放、限流及错误响应脱敏。"""
        status = "/api/v1/auth/registration-status"
        switch = "/api/v1/admin/settings/registration"
        captcha = "/api/v1/auth/registration-captcha"
        register = "/api/v1/auth/register"
        env = dict(self.env, STEP_PLATFORM_RUN_QUEUE_WORKERS="false",
                   STEP_PLATFORM_REGISTRATION_MAX_ATTEMPTS="6", STEP_PLATFORM_CAPTCHA_MAX_ATTEMPTS="4")
        password = "synthetic-registration-password"
        body = {"username": "试用自助", "password": password, "captcha_token": "fake-key", "captcha_answer": "AAAAA"}
        on = {"public_registration_enabled": True}
        with patch.dict(os.environ, env), TestClient(create_app()) as client:
            self.assertEqual(client.get(status).json(), {"public_registration_enabled": False})
            url_secret = client.get(captcha, params={"captcha_answer": "non-public-example"})
            self.assertEqual(url_secret.json(), {"error_code": "CREDENTIALS_IN_URL_FORBIDDEN"})
            self.assertNotIn("non-public-example", url_secret.text)
            self.assertEqual(client.post(register, json=body).status_code, 403)
            self.assertEqual(client.get(captcha).status_code, 403)
            self.assertEqual(client.patch(switch, json=on).status_code, 401)
            for credentials in (self.members[0], self.trial):
                self.assertEqual(client.patch(switch, auth=credentials, json=on).status_code, 403)
            self.assertEqual(client.patch(switch, auth=self.admin, json={"public_registration_enabled": "true"}).status_code, 422)
            for _ in range(2):
                self.assertEqual(client.patch(switch, auth=self.admin, json=on).json(), on)
            clock = [100]
            client.app.state.registration_captcha = RegistrationCaptcha(10, 4, clock=lambda: clock[0])

            def issue():
                with patch("app.auth.captcha.secrets.choice", return_value="A"):
                    response = client.get(captcha)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                data = response.json()
                self.assertIn("<svg", data["svg"])
                self.assertNotIn("<text", data["svg"])
                self.assertNotIn("AAAAA", data["svg"])
                self.assertNotIn("answer", data)
                return data["captcha_token"]

            def post(token, answer):
                return client.post(register, json={**body, "captcha_token": token, "captcha_answer": answer})

            first = issue()
            self.assertEqual(post(first, "WRONG").json(), {"error_code": "CAPTCHA_INVALID"})
            self.assertEqual(post(first, "AAAAA").status_code, 422)
            expired = issue()
            clock[0] += 11
            self.assertEqual(post(expired, "AAAAA").status_code, 422)
            live = issue()
            bad_signature = live[:-1] + ("0" if live[-1] != "0" else "1")
            self.assertEqual(post(bad_signature, "AAAAA").status_code, 422)
            accepted = post(live, "aaaaa")
            self.assertEqual(accepted.status_code, 201, accepted.text)
            self.assertEqual(accepted.json(), {"role": "TRIAL_USER", "trial_remaining": 5})
            self.assertEqual(post(issue(), "AAAAA").json(), {"error_code": "REGISTRATION_INVALID"})
            rejected = client.post(register, json=body, headers={"X-Forwarded-For": "192.0.2.55"})
            self.assertEqual(rejected.status_code, 429)
            self.assertEqual(client.get(captcha).status_code, 429)
            invalid = client.post(register, json={**body, "role": "SYS_ADMIN", "password": "private"})
            self.assertEqual(invalid.json(), {"error_code": "INVALID_REQUEST"})
            self.assertNotIn(password, rejected.text + accepted.text + invalid.text)

        with patch.dict(os.environ, env), TestClient(create_app()) as client:
            self.assertEqual(client.get(status).json(), on)
            off = {"public_registration_enabled": False}
            self.assertEqual(client.patch(switch, auth=self.admin, json=off).json(), off)
            self.assertEqual(client.post(register, json=body).status_code, 403)
        with self.engine.connect() as connection:
            row = connection.execute(select(User.role, User.is_trial, User.used_count, User.in_flight_count,
                                            User.password_hash).where(User.username == body["username"])).one()
            self.assertEqual(row[:4], ("TRIAL_USER", True, 0, 0))
            self.assertTrue(row.password_hash.startswith("$argon2id$"))
            actions = connection.execute(select(AuditLog.action, AuditLog.detail_json).where(
                AuditLog.action.in_(("PUBLIC_REGISTRATION_ENABLED", "PUBLIC_REGISTRATION_DISABLED", "TRIAL_USER_REGISTERED")),
            ).order_by(AuditLog.id)).all()
            self.assertEqual(actions, [("PUBLIC_REGISTRATION_ENABLED", {}), ("TRIAL_USER_REGISTERED", {}),
                                       ("PUBLIC_REGISTRATION_DISABLED", {})])

    def test_new_trial_uses_five_compares_then_binds_invite(self):
        """新账号通过真实 Worker 完成五次对比，升级企业后立即撤销旧令牌及试用身份。"""
        with patch.dict(os.environ, self.env), TestClient(create_app()) as client:
            self._rule(client, "全局试用规则", 1)
            self.assertEqual(client.patch("/api/v1/admin/settings/registration", auth=self.admin,
                                          json={"public_registration_enabled": True}).status_code, 200)
            with patch("app.auth.captcha.secrets.choice", return_value="A"):
                token = client.get("/api/v1/auth/registration-captcha").json()["captcha_token"]
            credentials = {"username": "self-service-trial", "password": "local-trial-strong-password"}
            joined = client.post("/api/v1/auth/register",
                                 json={**credentials, "captcha_token": token, "captcha_answer": "AAAAA"})
            self.assertEqual(joined.status_code, 201, joined.text)
            login = client.post("/api/v1/auth/token", json=credentials).json()
            self.assertEqual(login["role"], "TRIAL_USER")
            headers = {"Authorization": "Bearer " + login["access_token"]}
            files = {"file": ("fixture.step", _DEMO.read_bytes())}
            for remaining in range(4, -1, -1):
                queued = client.post("/api/v1/client/compare", headers=headers, files=files, data={"mode": "async"})
                self.assertEqual(queued.status_code, 202, queued.text)
                done = self._poll(client, queued.headers["Location"], headers=headers)
                self.assertEqual(done.status_code, 200, done.text)
                self.assertEqual(done.json()["trial_remaining"], remaining)
            sixth = client.post("/api/v1/client/compare", headers=headers, files=files, data={"mode": "async"})
            self.assertEqual(sixth.status_code, 403, sixth.text)
            self.assertEqual(sixth.json()["error_code"], "TRIAL_QUOTA_EXCEEDED")

            invite = {"enterprise_id": self.teams[0], "code": "synthetic-invite-009", "max_uses": 1,
                      "expires_at": "2099-01-01T00:00:00Z"}
            self.assertEqual(client.post("/api/v1/admin/invite-codes", auth=self.admin, json=invite).status_code, 200)
            self.assertEqual(client.post("/api/v1/auth/bind-invite", headers=headers,
                                         json={"code": invite["code"]}).json(), {"enterprise_id": self.teams[0]})
            self.assertEqual(client.get("/api/v1/models", headers=headers).status_code, 401)
            upgraded = client.post("/api/v1/auth/token", json=credentials).json()
            self.assertEqual((upgraded["role"], upgraded["enterprise_id"]), ("ENT_USER", self.teams[0]))
            enterprise_headers = {"Authorization": "Bearer " + upgraded["access_token"]}
            self.assertEqual(client.get("/api/v1/enterprise/models", headers=enterprise_headers).status_code, 200)
            queued = client.post("/api/v1/client/compare", headers=enterprise_headers, files=files, data={"mode": "async"})
            self.assertEqual(queued.status_code, 202, queued.text)
            done = self._poll(client, queued.headers["Location"], headers=enterprise_headers)
            self.assertEqual(done.status_code, 200, done.text)
            self.assertIsNone(done.json()["trial_remaining"])

    def test_registration_rechecks_switch_before_committing(self):
        """暂停在途注册的慢哈希并关闭开关，验证注册恢复后拒绝写入账号及审计。"""
        switch = "/api/v1/admin/settings/registration"
        env = dict(self.env, STEP_PLATFORM_RUN_QUEUE_WORKERS="false")
        with patch.dict(os.environ, env), TestClient(create_app()) as client:
            self.assertEqual(client.patch(switch, auth=self.admin, json={"public_registration_enabled": True}).status_code, 200)
            with patch("app.auth.captcha.secrets.choice", return_value="A"):
                token = client.get("/api/v1/auth/registration-captcha").json()["captcha_token"]
            hasher = client.app.state.auth_service.password_hasher
            hashing, resume = Event(), Event()

            def blocked_hash(password):
                hashing.set()
                if not resume.wait(15):
                    raise TimeoutError("等待测试关闭开关超时")
                return hasher.hash(password)

            substitute = SimpleNamespace(hash=blocked_hash, verify=hasher.verify)
            body = {"username": "in-flight-registration", "password": "test-register-password",
                    "captcha_token": token, "captcha_answer": "AAAAA"}
            with patch.object(client.app.state.auth_service, "password_hasher", substitute), ThreadPoolExecutor(1) as pool:
                pending = pool.submit(client.post, "/api/v1/auth/register", json=body)
                try:
                    self.assertTrue(hashing.wait(10))
                    off = client.patch(switch, auth=self.admin, json={"public_registration_enabled": False})
                    self.assertEqual(off.status_code, 200, off.text)
                finally:
                    resume.set()
                self.assertEqual(pending.result(timeout=15).status_code, 403)
        with self.engine.connect() as connection:
            self.assertIsNone(connection.execute(select(User.id).where(User.username == body["username"])).scalar_one_or_none())
            self.assertNotIn("TRIAL_USER_REGISTERED", connection.execute(select(AuditLog.action)).scalars().all())

    def test_cli_init_admin_idempotent_promotes_and_redacts(self):
        """通过实际 CLI 子进程验证建号、提升、密码版本更换、默认规则幂等和脱敏。"""
        backend = _INI.parent
        environment = dict(os.environ, **self.env, PYTHONPATH=str(backend), PYTHONIOENCODING="utf-8")

        def cli(name, password, *flags):
            response = subprocess.run(
                [sys.executable, "-m", "app.cli", "init-admin", "--username", name, *flags],
                env=dict(environment, STEP_PLATFORM_ADMIN_PASSWORD=password), cwd=backend,
                capture_output=True, encoding="utf-8", timeout=30,
            )
            self.assertNotIn(password, response.stdout + response.stderr)
            return response

        env = dict(self.env, STEP_PLATFORM_RUN_QUEUE_WORKERS="false")
        with patch.dict(os.environ, env), TestClient(create_app()) as client:
            first = cli("new-root", "cli-fresh-password", "--activate-default-rule")
            self.assertEqual(first.returncode, 0, first.stderr)
            repeated = cli("new-root", "cli-unused-password", "--activate-default-rule")
            self.assertEqual(repeated.returncode, 0, repeated.stderr)
            self.assertIn("已存在", repeated.stdout)
            self.assertEqual(client.post("/api/v1/auth/token", json={
                "username": "new-root", "password": "cli-fresh-password",
            }).json()["role"], "SYS_ADMIN")
            prior = client.post("/api/v1/auth/token", json={"username": self.trial[0], "password": self.trial[1]}).json()
            lifted = cli(self.trial[0], "cli-promotion-password", "--activate-default-rule")
            self.assertEqual(lifted.returncode, 0, lifted.stderr)
            self.assertEqual(client.get("/api/v1/models", headers={"Authorization": "Bearer " + prior["access_token"]}).status_code, 401)
            self.assertEqual(client.post("/api/v1/auth/token", json={
                "username": self.trial[0], "password": self.trial[1],
            }).status_code, 401)
            self.assertEqual(client.post("/api/v1/auth/token", json={
                "username": self.trial[0], "password": "cli-promotion-password",
            }).json()["role"], "SYS_ADMIN")
            mistaken = cli("new-root", "cli-fresh-password", "--password", "unknown-argument-marker")
            self.assertEqual(mistaken.returncode, 2)
            self.assertNotIn("unknown-argument-marker", mistaken.stderr)
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(select(func.count()).select_from(SimilarityRule).where(
                SimilarityRule.is_active.is_(True), SimilarityRule.enterprise_id.is_(None),
            )).scalar_one(), 1)
            events = connection.execute(select(AuditLog.action, AuditLog.detail_json).where(
                AuditLog.action.in_(("ADMIN_INITIALIZED", "RULE_ACTIVATED")),
            )).all()
            self.assertCountEqual(events, [("ADMIN_INITIALIZED", {}), ("ADMIN_INITIALIZED", {}), ("RULE_ACTIVATED", {})])

    def test_registration_settings_migration_rolls_back(self):
        """从当前版本回滚注册迁移再升级，确认账号保留，注册开关重新默认关闭。"""
        migration = Config(str(_INI))
        with self.engine.begin() as connection:
            migration.attributes["connection"] = connection
            command.downgrade(migration, "0003_compare_source")
            self.assertIsNone(connection.exec_driver_sql("SELECT to_regclass('registration_settings')").scalar_one())
            self.assertEqual(connection.execute(select(User.id).where(User.username == self.trial[0])).scalar_one(), self.trial_id)
            command.upgrade(migration, "head")
            self.assertFalse(connection.execute(select(RegistrationSettings.public_registration_enabled)).scalar_one())

    def test_admin_model_summary_is_scoped_and_independent_of_pagination(self):
        """使用超过一百条模型验证五态聚合、企业范围、空统计和管理员权限。"""
        states = ("PENDING", "INDEXING", "APPROVED", "PARSE_FAILED", "REJECTED")
        with self.engine.begin() as connection:
            uploader = connection.execute(select(User.id).where(User.username == self.members[0][0])).scalar_one()
            fixtures = [
                (self.teams[0], states[index % len(states)], index + 1) for index in range(105)
            ] + [(self.teams[1], status, 7) for status in ("PENDING", "APPROVED", "REJECTED")]
            connection.execute(Model.__table__.insert(), [
                dict(enterprise_id=team, md5=f"{index:032x}", model_name=f"测试件 {index}",
                     original_filename=f"part-{index}.step", file_size_bytes=1, storage_path=f"part-{index}.step",
                     uploader_id=uploader, status=status, selected_count=count)
                for index, (team, status, count) in enumerate(fixtures)
            ])

        env = dict(self.env, STEP_PLATFORM_RUN_QUEUE_WORKERS="false")
        path = "/api/v1/admin/models/summary"
        with patch.dict(os.environ, env), TestClient(create_app()) as client:
            enterprises = client.get("/api/v1/admin/enterprises", auth=self.admin)
            self.assertEqual(enterprises.status_code, 200, enterprises.text)
            self.assertEqual(
                {row["id"]: row["pending_total"] for row in enterprises.json()},
                {self.teams[0]: 21, self.teams[1]: 1},
            )
            for params, expected in (
                ({}, (108, 22, 22, 5586)),
                ({"enterprise_id": self.teams[0], "after_id": 100, "limit": 30, "status": "PENDING"}, (105, 21, 21, 5565)),
                ({"enterprise_id": self.teams[1]}, (3, 1, 1, 21)),
                ({"enterprise_id": 2**63 - 1}, (0, 0, 0, 0)),
            ):
                with self.subTest(params=params):
                    response = client.get(path, auth=self.admin, params=params)
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(response.json(), dict(zip(
                        ("model_total", "pending_total", "approved_total", "selection_total"), expected,
                    )))
            self.assertEqual(client.get(path).status_code, 401)
            for account in (self.members[0], self.trial):
                self.assertEqual(client.get(path, auth=account, params={"enterprise_id": self.teams[0]}).status_code, 403)
            self.assertEqual(client.get(path, auth=self.admin, params={"enterprise_id": 0}).status_code, 422)

    def test_admin_ledger_and_batch_review(self):
        """复测 int64 游标、五态筛选、批量冲突、直传审计及历史敏感详情的排除。"""
        env = dict(self.env, STEP_PLATFORM_RUN_QUEUE_WORKERS="false")
        path = "/api/v1/admin/models"
        with patch.dict(os.environ, env), TestClient(create_app()) as client:
            payload = _DEMO.read_bytes()
            pending = self._ingest(client, payload, name="First_100%.step")["accepted"][0]
            rejected = self._ingest(client, payload + b"\n", name="Second.step")["accepted"][0]
            direct_path = "/api/v1/models/batch-upload"
            direct_params = {"enterprise_id": self.teams[1]}
            files = {"files[]": ("direct.step", payload)}
            uploaded = client.post(direct_path, auth=self.admin, params=direct_params, files=files)
            self.assertEqual(uploaded.status_code, 202, uploaded.text)
            direct = uploaded.json()["accepted"][0]
            self.assertEqual(direct["status"], "INDEXING")
            duplicate = client.post(direct_path, auth=self.admin, params=direct_params, files=files)
            self.assertEqual(len(duplicate.json()["skipped_duplicates"]), 1)

            with self.engine.connect() as connection:
                uploader_id = connection.execute(select(Model.uploader_id).where(Model.id == pending["model_id"])).scalar_one()
            filtered = client.get(path, auth=self.admin, params={
                "status": "PENDING", "enterprise_id": self.teams[0], "name": "first_100%",
                "md5": pending["md5"].upper(), "uploader_id": uploader_id,
            })
            self.assertEqual(filtered.status_code, 200, filtered.text)
            row, = filtered.json()
            self.assertEqual(row["id"], pending["model_id"])
            self.assertEqual((row["uploader_name"], row["selected_count"], row["feature_payload"]),
                             (self.members[0][0], 0, None))
            self.assertTrue(row["uploaded_at"])
            for status, count in (("PENDING", 2), ("INDEXING", 1), ("APPROVED", 0), ("PARSE_FAILED", 0), ("REJECTED", 0)):
                self.assertEqual(len(client.get(path, auth=self.admin, params={"status": status}).json()), count)
            self.assertEqual(client.get(path, auth=self.admin, params={"after_id": 2**63 - 1}).json(), [])
            self.assertEqual(client.get(path, auth=self.admin, params={"after_id": 2**63}).status_code, 422)
            self.assertEqual(client.get(path, auth=self.admin, params={"status": "ANY"}).status_code, 422)
            page = client.get(path, auth=self.admin, params={"limit": 1}).json()
            self.assertEqual([row["id"] for row in page], [pending["model_id"]])
            page = client.get(path, auth=self.admin, params={"after_id": pending["model_id"], "limit": 1}).json()
            self.assertEqual([row["id"] for row in page], [rejected["model_id"]])
            page = client.get(path, auth=self.admin, params={"model_ids": [direct["model_id"], 2**63 - 1]}).json()
            self.assertEqual([(row["id"], row["status"]) for row in page], [(direct["model_id"], "INDEXING")])
            for params in ({"limit": 0}, {"limit": 101}, {"model_ids": [0]}, {"model_ids": [2**63]}):
                self.assertEqual(client.get(path, auth=self.admin, params=params).status_code, 422)
            self.assertEqual(client.get(path, auth=self.members[0], params={"model_ids": [direct["model_id"]]}).status_code, 403)
            path_enterprise = "/api/v1/enterprise/models"
            enterprise_page = client.get(path_enterprise, auth=self.members[0], params={"limit": 1}).json()
            self.assertEqual([row["id"] for row in enterprise_page], [pending["model_id"]])
            self.assertEqual(client.get(path_enterprise, auth=self.members[0], params={"limit": 101}).status_code, 422)

            batch = path + "/batch-review"
            rejected_id = rejected["model_id"]
            for body in (
                {"model_ids": [rejected_id], "action": "reject", "reason": "  "},
                {"model_ids": [rejected_id], "action": "reject", "reason": "损坏", "public_demo": True},
                {"model_ids": [rejected_id, rejected_id], "action": "approve"},
                {"model_ids": [2**63], "action": "approve"},
            ):
                self.assertEqual(client.post(batch, auth=self.admin, json=body).status_code, 422)
            approved = client.post(batch, auth=self.admin, json={
                "model_ids": [str(pending["model_id"]), direct["model_id"], 2**63 - 1],
                "action": "approve", "public_demo": True,
            })
            self.assertEqual(approved.status_code, 200, approved.text)
            self.assertEqual([row["status_code"] for row in approved.json()["results"]], [200, 409, 409])
            gate = Barrier(2)

            def reject_once(_):
                gate.wait(timeout=5)
                response = client.post(batch, auth=self.admin, json={
                    "model_ids": [rejected_id], "action": "reject", "reason": "  请重提  ",
                })
                self.assertEqual(response.status_code, 200, response.text)
                return response.json()["results"][0]["status_code"]

            with ThreadPoolExecutor(max_workers=2) as workers:
                self.assertCountEqual(workers.map(reject_once, range(2)), [200, 409])
            reviewed = client.get(path, auth=self.admin, params={"after_id": pending["model_id"]}).json()
            self.assertEqual([row["id"] for row in reviewed], [rejected_id, direct["model_id"]])
            self.assertEqual(reviewed[0]["reject_or_error_reason"], "请重提")
            self.assertTrue(client.get(path, auth=self.admin, params={"md5": pending["md5"],
                            "enterprise_id": self.teams[0]}).json()[0]["is_public_demo"])

            with self.engine.begin() as connection:
                connection.execute(AuditLog.__table__.insert().values(
                    action="INVITE_CREATED", target_type="invite", target_id=15,
                    detail_json={"nested": {"password": "test-password", "access_token": "test-token"},
                                 "note": "test-invite-code"},
                ))
            audit_path = "/api/v1/admin/audit-logs"
            audit = client.get(audit_path, auth=self.admin)
            for secret in ("test-password", "test-token", "test-invite-code", "detail_json"):
                self.assertNotIn(secret, audit.text)
            self.assertCountEqual(
                ((row["action"], row["target_id"]) for row in audit.json() if row["target_type"] == "model"),
                [("MODEL_DIRECT_UPLOADED", direct["model_id"]), ("MODEL_APPROVED_FOR_INDEXING", pending["model_id"]),
                 ("MODEL_REJECTED", rejected_id)],
            )
            cursor = audit.json()[-2]["id"]
            self.assertEqual(client.get(audit_path, auth=self.admin, params={"after_id": cursor}).json(), audit.json()[-1:])
            self.assertEqual(client.get(audit_path, auth=self.admin, params={"after_id": 2**63}).status_code, 422)

    def test_four_role_permissions_and_candidate_exclusion(self):
        """通过实际 ASGI 鉴权和 PostgreSQL Worker 验证四角色及非入库件零命中。"""
        ent_admin = ("enterprise-admin", "test-enterprise-password")
        auth = AuthService(self.engine, "p" * 32)
        identity = auth.register(*ent_admin)
        auth.set_role_or_enterprise(identity.user_id, role="ENT_ADMIN", enterprise_id=self.teams[0])
        payload = _DEMO.read_bytes()
        with patch.dict(os.environ, self.env), TestClient(create_app()) as client:
            self._rule(client, "全局", 1)
            public = self._ingest(client, payload)["accepted"][0]["model_id"]
            other = self._ingest(client, payload, user=1)["accepted"][0]["model_id"]
            pending = self._ingest(client, payload + b"\n", name="pending.step")["accepted"][0]["model_id"]
            failed = self._ingest(client, b"ISO-10303-21;\ninvalid", name="broken.step")["accepted"][0]["model_id"]
            for model, state in ((public, "APPROVED"), (other, "APPROVED"), (failed, "PARSE_FAILED")):
                response = client.post(f"/api/v1/admin/models/{model}/approve", auth=self.admin,
                                       json={"public_demo": model != other})
                self.assertEqual(response.status_code, 200, response.text)
                self._model_state(model, state)

            # 模拟仍有旧的就绪特征和公开标记，确保状态守卫本身挡住候选和预览。
            table = ModelFeature.__table__
            columns = [table.c.feature_version, table.c.feature_payload, table.c.sample_points_path,
                       table.c.glb_path, table.c.status]
            with self.engine.begin() as connection:
                feature = connection.execute(select(*columns).where(table.c.model_id == public)).mappings().one()
                connection.execute(table.insert().values(model_id=pending, **feature))
                connection.execute(table.update().where(table.c.model_id == failed).values(**feature))
                connection.execute(update(Model).where(Model.id.in_([pending, failed])).values(is_public_demo=True))

            for role, credentials, visible, ledger, target in (
                ("SYS_ADMIN", self.admin, {public, other}, None, None),
                ("ENT_ADMIN", ent_admin, {public}, {public, pending, failed}, self.teams[1]),
                ("ENT_USER", self.members[1], {other}, {other}, self.teams[0]),
                ("TRIAL_USER", self.trial, {public}, None, self.teams[1]),
            ):
                with self.subTest(role=role):
                    login = client.post("/api/v1/auth/login", json={"username": credentials[0], "password": credentials[1]})
                    self.assertEqual(login.json()["role"], role, login.text)
                    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
                    admin_status = 200 if role == "SYS_ADMIN" else 403
                    for endpoint in ("models", "models/pending", "audit-logs", "rules", "enterprises", "invite-codes"):
                        self.assertEqual(client.get(f"/api/v1/admin/{endpoint}", headers=headers).status_code, admin_status)
                    batch = client.post("/api/v1/admin/models/batch-review", headers=headers,
                                        json={"model_ids": [public], "action": "approve"})
                    self.assertEqual(batch.status_code, admin_status)
                    if role != "SYS_ADMIN":
                        for endpoint, body in (
                            ("enterprises", {"name": "越权企业", "code": "forbidden"}),
                            ("invite-codes", {"code": "forbidden", "enterprise_id": target, "max_uses": 1,
                                              "expires_at": "2099-01-01T00:00:00Z"}),
                            ("rules", {"name": "越权规则", "rule": {"weights": {f"D{i}": 100 if i == 1 else 0
                                                                             for i in range(1, 8)}}}),
                            (f"models/{pending}/approve", {"public_demo": True}),
                            (f"models/{pending}/reject", {"reason": "越权驳回"}),
                        ):
                            self.assertEqual(client.post(f"/api/v1/admin/{endpoint}", headers=headers, json=body).status_code, 403)
                        self.assertEqual(client.delete("/api/v1/admin/invite-codes/1", headers=headers).status_code, 403)
                        self.assertEqual(client.post("/api/v1/admin/rules/1/activate", headers=headers).status_code, 403)
                        response = client.post("/api/v1/models/batch-upload", headers=headers, params={"enterprise_id": target},
                                               files={"files[]": ("forbidden.step", payload)})
                        self.assertEqual(response.status_code, 403)
                    if role != "TRIAL_USER":
                        self.assertEqual(client.post("/api/v1/auth/bind-invite", headers=headers,
                                                     json={"code": "not-a-real-code"}).status_code, 403)
                    param = {"enterprise_id": target} if target is not None else {}
                    response = client.get("/api/v1/enterprise/models", headers=headers, params=param)
                    if ledger is None:
                        self.assertEqual(response.status_code, 403)
                    else:
                        self.assertEqual({row["id"] for row in response.json()}, ledger)
                    for model in {public, other, pending, failed} - visible:
                        if role != "SYS_ADMIN":
                            self.assertEqual(client.get(f"/api/v1/models/{model}", headers=headers).status_code, 404)
                            self.assertEqual(client.get(f"/api/v1/models/{model}/glb", headers=headers).status_code, 404)
                    job = client.post("/api/v1/compare/upload", headers=headers, params=param, files={"file": ("match.step", payload)})
                    self.assertEqual(job.status_code, 202, job.text)
                    done = self._poll(client, job.headers["Location"], headers=headers)
                    self.assertEqual(done.status_code, 200, done.text)
                    rows = done.json()["candidates"] + done.json()["needs_review_items"]
                    self.assertEqual({row["model_id"] for row in rows}, visible, done.text)

    def test_five_state_and_hybrid_workflow(self):
        """真实 Demo 原件经两层 Worker 入库与对比，覆盖五态、租户隔离、规则快照和 200/202。"""
        payload = _DEMO.read_bytes()
        with patch.dict(os.environ, self.env), TestClient(create_app()) as client:
            self.assertEqual(client.post("/api/v1/client/models/batch-upload", auth=self.trial,
                                         files={"files[]": ("part.step", payload)}).status_code, 403)
            rejected = self._ingest(client, payload)["accepted"][0]["model_id"]
            self.assertEqual(client.get(f"/api/v1/models/{rejected}", auth=self.members[0]).status_code, 404)
            response = client.post(f"/api/v1/admin/models/{rejected}/reject", auth=self.admin, json={"reason": "重新提交"})
            self.assertEqual(response.json()["status"], "REJECTED", response.text)
            first_row = self._ingest(client, payload)["accepted"][0]
            self.assertEqual(first_row["previous_status"], "REJECTED")
            first = first_row["model_id"]
            self.assertEqual(self._ingest(client, payload)["skipped_duplicates"][0]["existing_model_id"], first)
            other = self._ingest(client, payload, user=1)["accepted"][0]["model_id"]
            self.assertNotEqual(first, other)
            broken = self._ingest(client, b"ISO-10303-21;\ninvalid", name="bad.step")["accepted"][0]["model_id"]
            for model in (first, other, broken):
                response = client.post(f"/api/v1/admin/models/{model}/approve", auth=self.admin,
                                       json={"public_demo": model == first})
                self.assertEqual(response.json()["status"], "INDEXING", response.text)
            self._model_state(first, "APPROVED")
            self._model_state(other, "APPROVED")
            self._model_state(broken, "PARSE_FAILED")
            self.assertEqual(client.get(f"/api/v1/models/{broken}", auth=self.members[0]).status_code, 404)
            self.assertEqual(client.get(f"/api/v1/models/{other}/glb", auth=self.members[0]).status_code, 404)
            feature = client.get(f"/api/v1/models/{first}", auth=self.members[0]).json()["feature_payload"]
            self.assertEqual(feature["feature_version"], "1.0.0")
            self.assertNotIn("cache_refs", feature)

            global_rule = self._rule(client, "全局", 1)
            team_rule = self._rule(client, "企业 A", 2, self.teams[0])
            self.assertEqual(client.get("/api/v1/rules/active", auth=self.trial).json()["version"], global_rule["version"])
            self.assertEqual(client.get("/api/v1/rules/active", auth=self.members[0]).json()["version"], team_rule["version"])
            complete = client.post("/api/v1/client/compare", auth=self.members[0],
                                   files={"file": ("part.step", payload)}, params={"enterprise_id": self.teams[1]})
            self.assertEqual(complete.status_code, 200, complete.text)
            self.assertEqual(complete.json()["rule_version"], team_rule["version"])
            self.assertCountEqual([row["model_id"] for row in
                                   complete.json()["candidates"] + complete.json()["needs_review_items"]], [first])
            chosen = f"/api/v1/client/compare/{complete.json()['job_id']}/select"
            self.assertEqual(client.post(chosen, auth=self.members[0], json={"model_id": first}).json(), {"selected": True})
            self.assertEqual(client.post(chosen, auth=self.members[0], json={"model_id": first}).json(), {"selected": False})

            client.app.state.settings.sync_wait_timeout = 0.001
            queued = client.post("/api/v1/client/compare", data={"username": self.trial[0], "password": self.trial[1]},
                                 files={"file": ("part.step", payload)})
            self.assertEqual(queued.status_code, 202, queued.text)
            path = queued.headers["Location"]
            self.assertEqual(client.get(path, auth=self.members[0]).status_code, 404)
            self._rule(client, "新全局", 4)
            done = self._poll(client, path, self.trial)
            self.assertEqual(done.status_code, 200, done.text)
            self.assertEqual(done.json()["rule_version"], global_rule["version"])
            self.assertEqual(done.json()["trial_remaining"], 4)
            self.assertCountEqual([row["model_id"] for row in
                                   done.json()["candidates"] + done.json()["needs_review_items"]], [first])
            client.app.state.settings.sync_wait_timeout = 25
            damaged = client.post("/api/v1/compare/upload", auth=self.trial, data={"mode": "hybrid"},
                                  files={"file": ("broken.step", b"invalid")})
            self.assertEqual(damaged.status_code, 422, damaged.text)
            self.assertEqual(damaged.json()["error_code"], "INVALID_STEP_FILE")
            damaged_preview = f"/api/v1/compare/jobs/{damaged.json()['job_id']}/query/glb"
            self.assertEqual(client.get(damaged_preview, auth=self.trial).status_code, 404)
            web = client.post("/api/v1/compare/upload", auth=self.members[1], files={"file": ("part.step", payload)})
            self.assertEqual(web.status_code, 202, web.text)
            self.assertEqual(self._poll(client, web.headers["Location"], self.members[1]).status_code, 200)
            with self.engine.begin() as connection:
                connection.execute(update(Model).where(Model.id == first).values(is_public_demo=False))
            revoked = client.get(path, auth=self.trial).json()
            self.assertEqual((revoked["candidates"], revoked["needs_review_items"]), ([], []))
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(User.used_count, User.in_flight_count)
                                                    .where(User.id == self.trial_id)).one(), (1, 0))
                self.assertEqual(connection.execute(select(Model.selected_count).where(Model.id == first)).scalar_one(), 1)
                self.assertIn("MODEL_REJECTED", connection.execute(select(AuditLog.action)).scalars().all())

    def test_minimum_score_rule_and_result_count_round_trip(self):
        """真实任务贯通历史规则、写库兼容、同步与轮询计数、候选范围及试用结算。"""
        payload = _DEMO.read_bytes()
        with patch.dict(os.environ, self.env), TestClient(create_app()) as client:
            model_id = self._ingest(client, payload)["accepted"][0]["model_id"]
            approved = client.post(f"/api/v1/admin/models/{model_id}/approve", auth=self.admin,
                                   json={"public_demo": True})
            self.assertEqual(approved.status_code, 200, approved.text)
            self._model_state(model_id, "APPROVED")
            files = {"file": ("part.step", payload)}
            endpoint = "/api/v1/client/compare"

            disabled = self._rule(client, "未设置最低分", 2, min_reliable_score=None)
            zero = self._rule(client, "零分门槛", 2, self.teams[0], min_reliable_score=0)
            self.assertEqual(zero["rule"]["min_reliable_score"], 0)
            complete = client.post(endpoint, auth=self.members[0], files=files)
            self.assertEqual(complete.status_code, 200, complete.text)
            self.assertEqual(complete.json()["below_min_score_count"], 0)

            complete = client.post(endpoint, auth=self.trial, files=files)
            self.assertEqual(complete.status_code, 200, complete.text)
            self.assertIsNone(complete.json()["below_min_score_count"])
            with self.engine.begin() as connection:
                stored = connection.execute(select(SimilarityRule.missing_policy_json).where(
                    SimilarityRule.id == disabled["rule_id"],
                )).scalar_one()
                self.assertNotIn("min_reliable_score", stored)
                snapshot = connection.execute(select(CompareJob.rule_version_snapshot).where(
                    CompareJob.id == complete.json()["job_id"],
                )).scalar_one()
                self.assertNotIn("min_reliable_score", snapshot["rule"])
                feature = connection.execute(select(ModelFeature.feature_payload).where(
                    ModelFeature.model_id == model_id,
                )).scalar_one()
                feature["d2_volume"]["volume_mm3"] *= 2
                connection.execute(update(ModelFeature).where(ModelFeature.model_id == model_id)
                                   .values(feature_payload=feature))

            global_rule = self._rule(client, "试用最低分", 2, min_reliable_score=100)
            team_rule = self._rule(client, "企业最低分", 2, self.teams[0], min_reliable_score=100)
            complete = client.post(endpoint, auth=self.members[0], files=files)
            self.assertEqual(complete.status_code, 200, complete.text)
            self.assertEqual(complete.json()["rule_version"], team_rule["version"])
            client.app.state.settings.sync_wait_timeout = 0.001
            queued = client.post(endpoint, auth=self.trial, files=files)
            self.assertEqual(queued.status_code, 202, queued.text)
            self.assertNotIn("below_min_score_count", queued.json())
            url = queued.headers["Location"]
            self.assertEqual(client.get(url, auth=self.members[0]).status_code, 404)
            done = self._poll(client, url, self.trial)
            self.assertEqual(done.status_code, 200, done.text)
            self.assertEqual(done.json()["rule_version"], global_rule["version"])
            self.assertEqual(done.json()["trial_remaining"], 3)
            for result in (complete.json(), done.json()):
                self.assertEqual(result["below_min_score_count"], 1)
                self.assertEqual((result["candidates"], result["needs_review_items"]), ([], []))
                self.assertEqual(result["termination"], "exact_no_d5")
                with self.engine.connect() as connection:
                    self.assertEqual(connection.execute(select(CompareJob.below_min_score_count).where(
                        CompareJob.id == result["job_id"],
                    )).scalar_one(), 1)

    def test_concurrent_upload_and_mixed_queue_capacity_and_reaping(self):
        """并发重复件只建一条台账，企业与试用并发共用队列容量，启动定时器后释放超时预占。"""
        payload = _DEMO.read_bytes()
        off = dict(self.env, STEP_PLATFORM_RUN_QUEUE_WORKERS="false", STEP_PLATFORM_MAX_QUEUE_DEPTH="2")
        with patch.dict(os.environ, off), TestClient(create_app()) as client:
            self._rule(client, "全局", 1)
            upload_gate = Barrier(2)

            def upload(_):
                upload_gate.wait(timeout=5)
                return self._ingest(client, payload)

            with ThreadPoolExecutor(max_workers=2) as workers:
                outcomes = list(workers.map(upload, range(2)))
            self.assertEqual(sum(len(row["accepted"]) for row in outcomes), 1)
            self.assertEqual(sum(len(row["skipped_duplicates"]) for row in outcomes), 1)
            compare_gate = Barrier(3)

            def compare(actor):
                compare_gate.wait(timeout=5)
                return client.post("/api/v1/compare/upload", auth=actor, files={"file": ("part.step", payload)})

            with ThreadPoolExecutor(max_workers=3) as workers:
                responses = list(workers.map(compare, (self.trial, self.trial, self.members[0])))
            self.assertEqual(sorted(response.status_code for response in responses), [202, 202, 503])
            self.assertTrue(any(response.json().get("error_code") == "QUEUE_FULL" for response in responses))
            with self.engine.begin() as connection:
                trial_pending = connection.execute(select(TrialReservation.job_id)).scalars().all()
                self.assertGreaterEqual(len(trial_pending), 1)
                connection.execute(update(CompareJob).values(created_at=func.now() - timedelta(minutes=5)))
                connection.execute(update(TrialReservation).values(expires_at=func.now() - timedelta(seconds=2)))
                abandoned = connection.execute(update(Model).values(
                    status="INDEXING", indexing_started_at=func.now() - timedelta(minutes=5),
                ).returning(Model.id)).scalar_one()
        with patch.dict(os.environ, self.env), TestClient(create_app()) as client:
            for job in trial_pending:
                result = self._poll(client, f"/api/v1/compare/jobs/{job}", self.trial)
                self.assertEqual((result.status_code, result.json()["error_code"]), (409, "QUOTA_EXPIRED"))
            self._model_state(abandoned, "PARSE_FAILED")
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(User.used_count, User.in_flight_count)
                                                    .where(User.id == self.trial_id)).one(), (0, 0))
                self.assertEqual(connection.execute(select(CompareResult.id)).all(), [])

    def test_ten_http_submissions_share_one_trial_quota(self):
        """十路 HTTP 并发同时跨 Web/客户端入口提交，数据库只允许五次预占。"""
        overrides = dict(self.env, STEP_PLATFORM_RUN_QUEUE_WORKERS="false")
        with patch.dict(os.environ, overrides), TestClient(create_app()) as client:
            self._rule(client, "全局", 1)
            self.assertEqual(client.get("/api/v1/rules/active", auth=self.trial).status_code, 200)
            gate = Barrier(10)

            def submit(index):
                path = "/api/v1/compare/upload" if index % 2 else "/api/v1/client/compare"
                gate.wait(timeout=5)
                return client.post(path, auth=self.trial, data={"mode": "async"},
                                   files={"file": ("part.step", b"ISO-10303-21;")})

            with ThreadPoolExecutor(max_workers=10) as workers:
                responses = list(workers.map(submit, range(10)))
            self.assertEqual(sorted(response.status_code for response in responses), [202] * 5 + [403] * 5)
            self.assertTrue(all(response.json()["error_code"] == "TRIAL_QUOTA_EXCEEDED"
                                for response in responses if response.status_code == 403))
            with self.engine.connect() as connection:
                self.assertEqual(connection.execute(select(User.used_count, User.in_flight_count)
                                                    .where(User.id == self.trial_id)).one(), (0, 5))

    def test_web_previews_follow_job_owner_visibility_and_feature_snapshot(self):
        """真实 GLB 使用任务冻结版本，其他账号、客户端任务、非结果和撤回候选均不可读取。"""
        payload = _DEMO.read_bytes()
        with patch.dict(os.environ, self.env), TestClient(create_app()) as client:
            visible = self._ingest(client, payload)["accepted"][0]["model_id"]
            private = self._ingest(client, payload, user=1)["accepted"][0]["model_id"]
            for model in (visible, private):
                approved = client.post(f"/api/v1/admin/models/{model}/approve", auth=self.admin,
                                       json={"public_demo": model == visible})
                self.assertEqual(approved.status_code, 200, approved.text)
                self._model_state(model, "APPROVED")
            self._rule(client, "预览回归", 5)

            submitted = client.post("/api/v1/compare/upload", auth=self.trial, files={"file": ("part.step", payload)})
            self.assertEqual(submitted.status_code, 202, submitted.text)
            path = submitted.headers["Location"]
            result = self._poll(client, path, self.trial)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["feature_version"], "1.0.0")
            query_path = f"{path}/query/glb"
            candidate_path = f"{path}/models/{visible}/glb"
            for preview in (query_path, candidate_path):
                loaded = client.get(preview, auth=self.trial)
                self.assertEqual((loaded.status_code, loaded.content[:4]), (200, b"glTF"))
                self.assertEqual(loaded.headers["content-type"], "model/gltf-binary")
                self.assertEqual(loaded.headers["cache-control"], "private, no-store")
                for other in (self.members[0], self.members[1], self.admin):
                    self.assertEqual(client.get(preview, auth=other).status_code, 404)
                self.assertEqual(client.get(preview).status_code, 401)
            self.assertEqual(client.get(f"{path}/models/{private}/glb", auth=self.trial).status_code, 404)
            part = client.get(query_path, auth=self.trial, headers={"Range": "bytes=0-3"})
            self.assertEqual((part.status_code, part.content), (206, b"glTF"))
            self.assertEqual(part.headers["cache-control"], "private, no-store")

            client_job = client.post("/api/v1/client/compare", auth=self.members[0],
                                     files={"file": ("part.step", payload)}, data={"mode": "async"})
            self.assertEqual(client_job.status_code, 202, client_job.text)
            self.assertEqual(self._poll(client, client_job.headers["Location"], self.members[0]).status_code, 200)
            client_id = client_job.json()["job_id"]
            self.assertEqual(client.get(f"/api/v1/compare/jobs/{client_id}/query/glb", auth=self.members[0]).status_code, 404)

            with self.engine.begin() as connection:
                # 模拟特征指针切换，工作台必须继续读取冻结的旧版本。
                connection.execute(update(FeatureCatalog).values(active_feature_version="9.9.9"))
            self.assertEqual(client.get(candidate_path, auth=self.trial).status_code, 200)
            chosen = client.post(f"{path}/select", auth=self.trial, json={"model_id": str(visible)})
            self.assertEqual(chosen.json(), {"selected": True})
            with self.engine.begin() as connection:
                connection.execute(update(Model).where(Model.id == visible).values(is_public_demo=False))
            self.assertEqual(client.get(candidate_path, auth=self.trial).status_code, 404)
            self.assertEqual(client.get(query_path, auth=self.trial).status_code, 200)

    def test_invite_limits_and_int64_cursors(self):
        """P2 回归覆盖邀请码独立限流与过大分页游标的规范 422。"""
        overrides = dict(self.env, STEP_PLATFORM_INVITE_BIND_MAX_ATTEMPTS="2", STEP_PLATFORM_RUN_QUEUE_WORKERS="false")
        with patch.dict(os.environ, overrides), TestClient(create_app()) as client:
            for path in ("/admin/enterprises", "/admin/invite-codes", "/models", "/admin/models/pending", "/admin/rules"):
                response = client.get("/api/v1" + path, auth=self.admin, params={"after_id": 2**63})
                self.assertEqual((response.status_code, response.json()), (422, {"error_code": "INVALID_REQUEST"}))
            for status in (400, 400, 429):
                response = client.post("/api/v1/auth/bind-invite", auth=self.trial, json={"code": "invalid"})
                self.assertEqual(response.status_code, status, response.text)

    def test_direct_upload_and_chunked_body_cap(self):
        """系统管理员直传可入队，超限的分块上传在写台账前返回 413。"""
        overrides = dict(self.env, STEP_PLATFORM_RUN_QUEUE_WORKERS="false")
        with patch.dict(os.environ, overrides), TestClient(create_app()) as client:
            parameters = {"enterprise_id": self.teams[0]}
            payload = _DEMO.read_bytes()
            response = client.post("/api/v1/models/batch-upload", auth=self.members[0], params=parameters,
                                   files={"files[]": ("part.step", payload)})
            self.assertEqual(response.status_code, 403)
            response = client.post("/api/v1/models/batch-upload", auth=self.admin, params=parameters,
                                   files={"files[]": ("part.step", payload)})
            self.assertEqual(response.status_code, 202, response.text)
            self.assertEqual(response.json()["accepted"][0]["status"], "INDEXING")
            client.app.state.settings.max_upload_request_bytes = 300
            chunks = [b'--test\r\nContent-Disposition: form-data; name="files[]"; filename="big.step"\r\n\r\n',
                      b"x" * 512, b"\r\n--test--\r\n"]
            response = client.post("/api/v1/models/batch-upload", auth=self.admin, params=parameters,
                                   headers={"content-type": "multipart/form-data; boundary=test"}, content=iter(chunks))
            self.assertEqual((response.status_code, response.json()), (413, {"error_code": "UPLOAD_TOO_LARGE"}))
