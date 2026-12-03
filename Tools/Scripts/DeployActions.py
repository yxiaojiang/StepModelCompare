#!/usr/bin/env python3
"""执行 Windows 本地部署与启停，由桌面面板在后台线程调用。

使用 Python 标准库调度现有 Python、npm、Nginx 与 PostgreSQL 环境。
业务服务以独立进程运行，通过运行目录中的状态文件跨面板会话管理。
"""

from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import quote
import urllib.request


SCRIPTS_DIR = Path(__file__).resolve().parent
TOOLS_DIR = SCRIPTS_DIR.parent
PROJECT_ROOT = TOOLS_DIR.parent
PLATFORM_DIR = PROJECT_ROOT / "Platform"
BACKEND_DIR = PLATFORM_DIR / "backend"
FRONTEND_DIR = PLATFORM_DIR / "frontend"
DEPLOY_TEMPLATE_DIR = PLATFORM_DIR / "deploy"
DEFAULT_DEPLOY_DIR = PROJECT_ROOT / "Deploy"
LOGGER = logging.getLogger(__name__)
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def now_iso() -> str:
    """返回当前 UTC 时间的 ISO 8601 字符串。"""
    return datetime.now(timezone.utc).isoformat()


def log(msg: str) -> None:
    """将部署进度消息 msg 交给面板日志处理器，无返回值。"""
    LOGGER.info(msg)


def is_pid_alive(pid: int | None) -> bool:
    """按进程号 pid 查询进程是否仍在运行，无效或不可查询时返回 False。"""
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def check_tcp_open(host: str, port: int, timeout: float = 0.6) -> bool:
    """在 timeout 秒内尝试连接指定 host 和 port，返回 TCP 是否可达。"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def check_port_free(port: int) -> bool:
    """检查回环地址的 port 是否可绑定，返回可用状态。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def detect_python313() -> dict[str, object]:
    """检测 Python 3.13，返回可用状态、控制台解释器路径和版本。"""
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        executable = executable.with_name("python.exe")
    commands = [[str(executable)]]
    launcher = shutil.which("py.exe")
    if launcher:
        commands.append([launcher, "-3.13"])
    for candidate in (Path(r"C:\Python313\python.exe"), shutil.which("python")):
        if candidate and Path(candidate).is_file():
            commands.append([str(candidate)])
    probe = "import sys; print(sys.executable); print(sys.version.split()[0])"
    for command in commands:
        try:
            out = subprocess.check_output(
                [*command, "-X", "utf8", "-c", probe],
                encoding="utf-8", stderr=subprocess.STDOUT, timeout=5, creationflags=NO_WINDOW,
            )
            path, version = out.strip().splitlines()
            if version.split(".")[:2] == ["3", "13"]:
                return {"ok": True, "path": path, "version": f"Python {version}"}
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
    return {"ok": False, "path": "", "version": "未检测到 Python 3.13"}


def detect_npm() -> dict[str, object]:
    """检测 Node.js 与 npm，返回可用状态、npm 路径和版本。"""
    npm_path = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm_path and Path(r"C:\Program Files\nodejs\npm.cmd").is_file():
        npm_path = r"C:\Program Files\nodejs\npm.cmd"
    node_path = shutil.which("node.exe") or shutil.which("node")
    if not node_path and Path(r"C:\Program Files\nodejs\node.exe").is_file():
        node_path = r"C:\Program Files\nodejs\node.exe"
    if npm_path and node_path:
        try:
            node_v = subprocess.check_output([node_path, "-v"], text=True, timeout=5, creationflags=NO_WINDOW).strip()
            npm_v = subprocess.check_output([npm_path, "-v"], text=True, timeout=5, creationflags=NO_WINDOW).strip()
            return {"ok": True, "path": npm_path, "version": f"Node {node_v} / npm {npm_v}"}
        except Exception:
            pass
    return {"ok": False, "path": "", "version": "未检测到 Node.js / npm"}


def detect_nginx() -> dict[str, object]:
    """检测 Windows 上的 Nginx，返回可用状态、程序路径与版本。"""
    candidates: list[str] = []
    which_nginx = shutil.which("nginx.exe") or shutil.which("nginx")
    if which_nginx:
        candidates.append(which_nginx)
    for pattern_root in (Path(r"D:\tools"), Path(r"C:\tools"), Path(r"D:\\"), Path(r"C:\\")):
        if not pattern_root.exists():
            continue
        for sub in ("nginx/nginx.exe", "nginx.exe"):
            p = pattern_root / sub
            if p.is_file():
                candidates.append(str(p))
        try:
            for item in pattern_root.iterdir():
                if item.is_dir() and "nginx" in item.name.lower():
                    exe = item / "nginx.exe"
                    if exe.is_file():
                        candidates.append(str(exe))
        except OSError:
            pass
    for cand in candidates:
        try:
            proc = subprocess.run([cand, "-v"], capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW)
            ver = (proc.stderr or proc.stdout).strip()
            return {"ok": True, "path": cand, "version": ver or "已检测到 nginx.exe"}
        except Exception:
            continue
    return {"ok": False, "path": "", "version": "未检测到 Nginx for Windows"}


def detect_postgres(host: str = "127.0.0.1", port: int = 5432) -> dict[str, object]:
    """检测 host 和 port 的数据库端口及本机 psql，返回连接状态、路径与版本。"""
    psql_path = shutil.which("psql.exe") or shutil.which("psql") or ""
    if not psql_path:
        pg_root = Path(r"C:\Program Files\PostgreSQL")
        if pg_root.exists():
            versions = sorted(pg_root.iterdir(), reverse=True)
            for v in versions:
                cand = v / "bin" / "psql.exe"
                if cand.is_file():
                    psql_path = str(cand)
                    break
    port_open = check_tcp_open(host, port)
    ver = ""
    if psql_path:
        try:
            ver = subprocess.check_output([psql_path, "--version"], text=True, timeout=5, creationflags=NO_WINDOW).strip()
        except Exception:
            ver = "已找到 psql.exe"
    if port_open:
        status_text = f"服务运行中 ({host}:{port})" + (f" · {ver}" if ver else "")
        return {"ok": True, "running": True, "path": psql_path, "version": status_text}
    if psql_path:
        return {"ok": False, "running": False, "path": psql_path, "version": f"已安装但端口 {port} 未响应 ({ver})"}
    return {"ok": False, "running": False, "path": "", "version": "未检测到 PostgreSQL（请安装并启动服务）"}


def load_saved_config(deploy_dir: Path) -> dict[str, object]:
    """读取 deploy_dir 中的设置；文件缺失、不可读或格式无效时返回空字典。"""
    cfg_file = deploy_dir / "deploy-config.json"
    if cfg_file.is_file():
        try:
            config = json.loads(cfg_file.read_text(encoding="utf-8"))
            return config if isinstance(config, dict) else {}
        except Exception:
            return {}
    return {}


def save_config(deploy_dir: Path, cfg: dict[str, object]) -> None:
    """将 cfg 中的可持久化字段保存到 deploy_dir。写入失败时抛出 OSError。"""
    deploy_dir.mkdir(parents=True, exist_ok=True)
    # 不把明文数据库管理员密码或平台管理员密码落盘，只保存路径、端口、非密码字段和持久化密钥。
    to_save = {
        "python_path": cfg.get("python_path", ""),
        "npm_path": cfg.get("npm_path", ""),
        "nginx_path": cfg.get("nginx_path", ""),
        "deploy_dir": str(deploy_dir),
        "vault_dir": cfg.get("vault_dir", ""),
        "runtime_dir": cfg.get("runtime_dir", ""),
        "db_host": cfg.get("db_host", "127.0.0.1"),
        "db_port": int(cfg.get("db_port", 5432)),
        "db_name": cfg.get("db_name", "step_local"),
        "db_user": cfg.get("db_user", "step_local"),
        "pg_admin_user": cfg.get("pg_admin_user", "postgres"),
        "port": int(cfg.get("port", 8080)),
        "backend_port": int(cfg.get("backend_port", 8000)),
        "body_limit": int(cfg.get("body_limit", 256000000)),
        "form_limit": int(cfg.get("form_limit", 8000000)),
        "auth_pepper": cfg.get("auth_pepper", ""),
        "jwt_secret": cfg.get("jwt_secret", ""),
        "admin_username": cfg.get("admin_username", "local-admin"),
        "activate_default_rule": bool(cfg.get("activate_default_rule", True)),
    }
    cfg_file = deploy_dir / "deploy-config.json"
    tmp = cfg_file.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(to_save, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, cfg_file)


def read_runtime_state(runtime_dir: Path) -> dict[str, object] | None:
    """从 runtime_dir 读取当前服务状态；没有有效记录时返回 None。"""
    state_file = runtime_dir / "state.json"
    if not state_file.is_file():
        return None
    try:
        return json.loads(state_file.read_text(encoding="utf-8"))
    except Exception:
        return None


def write_runtime_state(runtime_dir: Path, state: dict[str, object]) -> None:
    """原子写入 runtime_dir 下的服务状态 state。写入失败时抛出 OSError。"""
    runtime_dir.mkdir(parents=True, exist_ok=True)
    tmp = runtime_dir / "state.json.tmp"
    target = runtime_dir / "state.json"
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)


def get_runtime_dir(cfg: dict[str, object]) -> Path:
    """根据 cfg 返回绝对运行目录，未填写时使用部署目录下的 runtime。"""
    deploy_dir = Path(str(cfg.get("deploy_dir") or DEFAULT_DEPLOY_DIR)).resolve()
    return Path(str(cfg.get("runtime_dir") or (deploy_dir / "runtime"))).resolve()


def format_nginx_path(p: Path) -> str:
    """返回适用于 Nginx 配置的绝对路径；p 含不支持的字符时抛出 ValueError。"""
    resolved = str(p.resolve())
    if any(ch in resolved for ch in ('"', "$", "\r", "\n")):
        raise ValueError(f"Nginx 路径不能包含双引号、美元符号或换行：{resolved}")
    return resolved.replace("\\", "/")


def run_streamed(cmd: list[str], cwd: Path, env: dict[str, str], label: str) -> None:
    """在 cwd 中用 env 执行 cmd，并按 label 串流输出；命令失败时抛出异常。"""
    log(f"▶ {label} ...")
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=NO_WINDOW,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        text = line.rstrip("\r\n")
        if text:
            log(f"  {text}")
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"{label} 失败（退出码 {rc}）。")


def build_backend_env(cfg: dict[str, object], vault_dir: Path) -> dict[str, str]:
    """根据 cfg 和 vault_dir 返回后端环境变量；缺少数据库密码或密钥时抛出 ValueError。"""
    db_host = str(cfg.get("db_host", "127.0.0.1")).strip()
    db_port = int(cfg.get("db_port", 5432))
    db_name = str(cfg.get("db_name", "step_local")).strip()
    db_user = str(cfg.get("db_user", "step_local")).strip()
    db_pass = str(cfg.get("db_password", ""))
    if not db_pass:
        raise ValueError("请填写应用数据库（step_local）密码。")

    auth_pepper = str(cfg.get("auth_pepper", "")).strip()
    jwt_secret = str(cfg.get("jwt_secret", "")).strip()
    if not auth_pepper or not jwt_secret:
        raise ValueError("请填写或生成 AUTH_PEPPER 和 JWT_SECRET。")

    encoded_user = quote(db_user, safe="")
    encoded_pass = quote(db_pass, safe="")
    db_url = f"postgresql+psycopg://{encoded_user}:{encoded_pass}@{db_host}:{db_port}/{db_name}"

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(BACKEND_DIR.resolve())
    env["STEP_PLATFORM_DATABASE_URL"] = db_url
    env["STEP_PLATFORM_MODEL_VAULT"] = str(vault_dir.resolve())
    env["STEP_PLATFORM_AUTH_PEPPER"] = auth_pepper
    env["STEP_PLATFORM_JWT_SECRET"] = jwt_secret
    env["STEP_PLATFORM_RUN_QUEUE_WORKERS"] = "true"
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["STEP_PLATFORM_MAX_UPLOAD_REQUEST_BYTES"] = str(int(cfg.get("body_limit", 256000000)))
    return env


def verify_db_connection(venv_python: Path, cfg: dict[str, object]) -> None:
    """使用 venv_python 按 cfg 预检数据库连接。连接或执行失败时抛出异常。"""
    db_host = str(cfg.get("db_host", "127.0.0.1")).strip()
    db_port = int(cfg.get("db_port", 5432))
    db_name = str(cfg.get("db_name", "step_local")).strip()
    db_user = str(cfg.get("db_user", "step_local")).strip()
    db_pass = str(cfg.get("db_password", ""))
    if not db_pass:
        raise ValueError("请填写应用数据库（step_local）密码。")

    # ==========================================
    # 使用部署虚拟环境中的 psycopg 做一次短超时直连测试
    # ==========================================
    script = (
        "import os, sys, psycopg\n"
        "host = os.environ['CHK_DB_HOST']\n"
        "port = int(os.environ['CHK_DB_PORT'])\n"
        "user = os.environ['CHK_DB_USER']\n"
        "password = os.environ['CHK_DB_PASS']\n"
        "dbname = os.environ['CHK_DB_NAME']\n"
        "try:\n"
        "    with psycopg.connect(\n"
        "        host=host, port=port, user=user, password=password, dbname=dbname, connect_timeout=5\n"
        "    ) as conn:\n"
        "        with conn.cursor() as cur:\n"
        "            cur.execute('SELECT 1')\n"
        "            cur.fetchone()\n"
        "    print(f'数据库连接预检通过：{user}@{host}:{port}/{dbname}')\n"
        "except psycopg.OperationalError as exc:\n"
        "    msg = str(exc).strip()\n"
        "    print(f'无法连接应用数据库（{user}@{host}:{port}/{dbname}）：')\n"
        "    print('  可能原因：1) 应用数据库密码与首次部署时设置的不一致；2) 数据库或角色尚未初始化；3) PostgreSQL 服务未启动。')\n"
        "    print(f'  底层详情：{msg}')\n"
        "    sys.exit(1)\n"
    )
    env = os.environ.copy()
    env.update({
        "PYTHONUTF8": "1",
        "PGCLIENTENCODING": "UTF8",
        "CHK_DB_HOST": db_host,
        "CHK_DB_PORT": str(db_port),
        "CHK_DB_USER": db_user,
        "CHK_DB_PASS": db_pass,
        "CHK_DB_NAME": db_name,
    })
    run_streamed([str(venv_python), "-c", script], PROJECT_ROOT, env, "预检应用数据库连接")


def init_postgres_db_with_venv(venv_python: Path, cfg: dict[str, object]) -> None:
    """使用 venv_python 和 cfg 中的管理凭据初始化数据库。缺少凭据或执行失败时抛出异常。"""
    pg_admin_user = str(cfg.get("pg_admin_user", "postgres")).strip() or "postgres"
    pg_admin_pass = str(cfg.get("pg_admin_password", ""))
    if not pg_admin_pass:
        raise ValueError("已勾选自动初始化数据库，请填写 PostgreSQL 管理员密码。")

    db_host = str(cfg.get("db_host", "127.0.0.1")).strip()
    db_port = int(cfg.get("db_port", 5432))
    db_name = str(cfg.get("db_name", "step_local")).strip()
    db_user = str(cfg.get("db_user", "step_local")).strip()
    db_pass = str(cfg.get("db_password", ""))

    script = (
        "import os, sys, psycopg\n"
        "from psycopg import sql\n"
        "host = os.environ['INIT_PG_HOST']\n"
        "port = int(os.environ['INIT_PG_PORT'])\n"
        "admin_user = os.environ['INIT_PG_ADMIN_USER']\n"
        "admin_pass = os.environ['INIT_PG_ADMIN_PASS']\n"
        "app_user = os.environ['INIT_APP_USER']\n"
        "app_pass = os.environ['INIT_APP_PASS']\n"
        "app_db = os.environ['INIT_APP_DB']\n"
        "try:\n"
        "    conn = psycopg.connect(\n"
        "        host=host, port=port, user=admin_user, password=admin_pass,\n"
        "        dbname='postgres', autocommit=True, connect_timeout=5\n"
        "    )\n"
        "except psycopg.OperationalError as exc:\n"
        "    print(f'登录 PostgreSQL 超级管理员（{admin_user}@{host}:{port}）失败：')\n"
        "    print('  请确认填写的是「安装 PostgreSQL 软件时设置的管理员密码」（该密码用于验证登录，不能在此处直接修改）。')\n"
        "    print(f'  底层详情：{str(exc).strip()}')\n"
        "    sys.exit(1)\n"
        "with conn:\n"
        "    with conn.cursor() as cur:\n"
        "        cur.execute('SELECT 1 FROM pg_roles WHERE rolname = %s', (app_user,))\n"
        "        if cur.fetchone():\n"
        "            cur.execute(sql.SQL('ALTER ROLE {} WITH LOGIN PASSWORD {}').format(sql.Identifier(app_user), sql.Literal(app_pass)))\n"
        "            print(f'角色 {app_user} 已存在，已更新密码。')\n"
        "        else:\n"
        "            cur.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(app_user), sql.Literal(app_pass)))\n"
        "            print(f'已创建角色 {app_user}。')\n"
        "        cur.execute('SELECT 1 FROM pg_database WHERE datname = %s', (app_db,))\n"
        "        if cur.fetchone():\n"
        "            print(f'数据库 {app_db} 已存在，跳过创建。')\n"
        "        else:\n"
        "            cur.execute(sql.SQL('CREATE DATABASE {} OWNER {}').format(sql.Identifier(app_db), sql.Identifier(app_user)))\n"
        "            print(f'已创建数据库 {app_db}。')\n"
    )
    env = os.environ.copy()
    env.update({
        "PYTHONUTF8": "1",
        "PGCLIENTENCODING": "UTF8",
        "INIT_PG_HOST": db_host,
        "INIT_PG_PORT": str(db_port),
        "INIT_PG_ADMIN_USER": pg_admin_user,
        "INIT_PG_ADMIN_PASS": pg_admin_pass,
        "INIT_APP_USER": db_user,
        "INIT_APP_PASS": db_pass,
        "INIT_APP_DB": db_name,
    })
    run_streamed([str(venv_python), "-c", script], PROJECT_ROOT, env, "初始化 PostgreSQL 角色与数据库")


def stop_services(runtime_dir: Path) -> None:
    """停止 runtime_dir 指定的服务。进程未退出时保留状态，并抛出 RuntimeError。"""
    state = read_runtime_state(runtime_dir)
    if not state:
        log("未发现运行中的服务状态文件（服务可能已停止）。")
        return

    proxy_pid = state.get("proxy_pid")
    backend_pid = state.get("backend_pid")
    nginx_exe = state.get("nginx_exe")
    prefix = state.get("prefix")
    stop_file = runtime_dir / "stop-backend"

    if is_pid_alive(proxy_pid) and nginx_exe and prefix:
        log("▶ 正在停止 Nginx ...")
        result = subprocess.run(
            [str(nginx_exe), "-p", str(prefix), "-c", "nginx.conf", "-s", "quit"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
            creationflags=NO_WINDOW,
        )
        if result.returncode and is_pid_alive(proxy_pid):
            raise RuntimeError(f"Nginx 停止命令失败：{result.stderr.strip() or result.returncode}")
        for _ in range(40):
            if not is_pid_alive(proxy_pid):
                break
            time.sleep(0.25)
        if is_pid_alive(proxy_pid):
            raise RuntimeError("Nginx 仍在退出，请稍后重试停止服务。")
        log("  Nginx 已停止。")

    if is_pid_alive(backend_pid):
        log("▶ 正在优雅停止后端服务（等待在途任务结束）...")
        stop_file.write_text("stop", encoding="utf-8")
        for _ in range(120):
            if not is_pid_alive(backend_pid):
                break
            time.sleep(0.5)
        if is_pid_alive(backend_pid):
            raise RuntimeError("后端仍在等待在途任务结束，请稍后重试停止服务。")
        log("  后端服务已停止。")

    stop_file.unlink(missing_ok=True)
    (runtime_dir / "state.json").unlink(missing_ok=True)
    log("✅ 服务已全部停止。")


def check_health(runtime_dir: Path) -> dict[str, object]:
    """检查 runtime_dir 中记录的进程、数据库与前端，返回状态、说明及可用地址。"""
    state = read_runtime_state(runtime_dir)
    if not state:
        return {"ok": False, "message": "服务尚未启动。"}
    proxy_ok = is_pid_alive(state.get("proxy_pid"))
    backend_ok = is_pid_alive(state.get("backend_pid"))
    if not proxy_ok or not backend_ok:
        return {
            "ok": False,
            "message": f"进程异常（Nginx={'运行中' if proxy_ok else '已退出'}，后端={'运行中' if backend_ok else '已退出'}）。",
            "origin": state.get("origin"),
        }
    origin = str(state["origin"])
    try:
        with urllib.request.urlopen(f"{origin}/health", timeout=3) as resp:
            health_json = json.loads(resp.read().decode("utf-8"))
        with urllib.request.urlopen(f"{origin}/", timeout=3) as resp:
            front_status = resp.status
            body = resp.read().decode("utf-8", errors="ignore")
        if health_json.get("status") == "ok" and front_status == 200 and "/assets/" in body:
            return {
                "ok": True,
                "origin": origin,
                "database": health_json.get("status"),
                "frontend": front_status,
                "message": f"健康检查通过：database=ok, frontend=200 ({origin})",
            }
        return {"ok": False, "origin": origin, "message": "健康检查返回内容异常。"}
    except Exception as exc:
        return {"ok": False, "origin": origin, "message": f"无法访问服务：{exc}"}


def start_services_only(cfg: dict[str, object]) -> dict[str, object]:
    """使用 cfg 启动已部署服务并返回健康结果。配置无效、启动或探活失败时抛出异常。"""
    deploy_dir = Path(str(cfg.get("deploy_dir") or DEFAULT_DEPLOY_DIR)).resolve()
    vault_dir = Path(str(cfg.get("vault_dir") or (deploy_dir / "vault"))).resolve()
    runtime_dir = get_runtime_dir(cfg)
    frontend_deploy_dir = deploy_dir / "frontend"
    venv_python = deploy_dir / "venv" / "Scripts" / "python.exe"
    nginx_exe = Path(str(cfg.get("nginx_path", "")).strip())

    if not venv_python.is_file():
        raise RuntimeError(f"未找到部署环境的 Python：{venv_python}，请先执行「一键部署」。")
    if not frontend_deploy_dir.is_dir() or not (frontend_deploy_dir / "index.html").is_file():
        raise RuntimeError(f"未找到已构建的前端产物：{frontend_deploy_dir}，请先执行「一键部署」。")
    if not nginx_exe.is_file():
        raise RuntimeError(f"Nginx 路径无效：{nginx_exe}")
    nginx_exe = nginx_exe.resolve()

    port = int(cfg.get("port", 8080))
    backend_port = int(cfg.get("backend_port", 8000))
    if port == backend_port:
        raise ValueError("网页端口和后端端口不能相同。")
    env = build_backend_env(cfg, vault_dir)
    verify_db_connection(venv_python, cfg)

    existing = read_runtime_state(runtime_dir)
    if existing and (is_pid_alive(existing.get("proxy_pid")) or is_pid_alive(existing.get("backend_pid"))):
        log("检测到已有运行中的服务，先自动停止旧实例...")
        stop_services(runtime_dir)

    if not check_port_free(port):
        raise RuntimeError(f"网页端口 {port} 已被其他程序占用，请换一个端口。")
    if not check_port_free(backend_port):
        raise RuntimeError(f"后端端口 {backend_port} 已被其他程序占用，请换一个端口。")

    vault_dir.mkdir(parents=True, exist_ok=True)
    (runtime_dir / "logs").mkdir(parents=True, exist_ok=True)
    (runtime_dir / "temp").mkdir(parents=True, exist_ok=True)

    body_limit = int(cfg.get("body_limit", 256000000))
    form_limit = min(int(cfg.get("form_limit", 8000000)), body_limit)
    prefix = format_nginx_path(runtime_dir).rstrip("/") + "/"
    template = (DEPLOY_TEMPLATE_DIR / "nginx.conf.template").read_text(encoding="utf-8")
    nginx_conf = (
        template.replace("@LISTEN_PORT@", str(port))
        .replace("@BACKEND_PORT@", str(backend_port))
        .replace("@TLS_LISTEN@", "")
        .replace("@TLS_CONFIG@", "")
        .replace("@BODY_LIMIT@", str(body_limit))
        .replace("@FORM_LIMIT@", str(form_limit))
        .replace("@DIST@", format_nginx_path(frontend_deploy_dir))
    )
    (runtime_dir / "nginx.conf").write_text(nginx_conf, encoding="utf-8")

    run_streamed([str(nginx_exe), "-p", prefix, "-c", "nginx.conf", "-t"], runtime_dir, env, "校验 Nginx 配置")

    stop_file = runtime_dir / "stop-backend"
    if stop_file.exists():
        stop_file.unlink()

    creationflags = NO_WINDOW | (subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
    with (runtime_dir / "backend.out.log").open("ab") as out_log, (runtime_dir / "backend.error.log").open("ab") as err_log:
        log(f"▶ 启动后端服务 (127.0.0.1:{backend_port}) ...")
        backend_proc = subprocess.Popen(
            [str(venv_python), str(DEPLOY_TEMPLATE_DIR / "local_backend.py"), str(backend_port), str(stop_file)],
            cwd=str(BACKEND_DIR),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out_log,
            stderr=err_log,
            creationflags=creationflags,
        )

    origin = f"http://127.0.0.1:{port}"
    proxy_proc = None
    try:
        log(f"▶ 启动 Nginx (127.0.0.1:{port}) ...")
        proxy_proc = subprocess.Popen(
            [str(nginx_exe), "-p", prefix, "-c", "nginx.conf"],
            cwd=str(runtime_dir),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        write_runtime_state(runtime_dir, {
            "origin": origin,
            "nginx_exe": str(nginx_exe),
            "prefix": prefix,
            "proxy_pid": proxy_proc.pid,
            "backend_pid": backend_proc.pid,
            "started_at": now_iso(),
        })
    except OSError:
        # 状态尚未保存，直接回收本次启动的进程，避免留下无法从面板管理的实例。
        if proxy_proc is not None:
            proxy_proc.terminate()
        backend_proc.terminate()
        raise

    log("▶ 等待服务就绪（探活 /health 和前端页面）...")
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        res = check_health(runtime_dir)
        if res.get("ok"):
            log(f"🎉 {res['message']}")
            return res
        if not is_pid_alive(backend_proc.pid) or not is_pid_alive(proxy_proc.pid):
            break
        time.sleep(0.5)

    log("❌ 服务启动超时或进程意外退出，正在自动清理...")
    err_path = runtime_dir / "backend.error.log"
    if err_path.is_file():
        tail = err_path.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
        if tail:
            log("--- backend.error.log 最近输出 ---")
            for line in tail:
                log(f"  {line}")
    stop_services(runtime_dir)
    raise RuntimeError(f"服务未能在 45 秒内就绪，请检查 {runtime_dir} 下的日志。")


def full_deploy(cfg: dict[str, object]) -> dict[str, object]:
    """按 cfg 安装、构建、迁移与启动，返回健康结果；配置或部署步骤失败时抛出异常。"""
    python_path = Path(str(cfg.get("python_path", "")).strip())
    npm_path = Path(str(cfg.get("npm_path", "")).strip())
    nginx_path = Path(str(cfg.get("nginx_path", "")).strip())
    deploy_dir = Path(str(cfg.get("deploy_dir") or DEFAULT_DEPLOY_DIR)).resolve()
    vault_dir = Path(str(cfg.get("vault_dir") or (deploy_dir / "vault"))).resolve()
    runtime_dir = get_runtime_dir(cfg)
    venv_dir = deploy_dir / "venv"
    venv_python = venv_dir / "Scripts" / "python.exe"
    frontend_deploy_dir = deploy_dir / "frontend"

    if not python_path.is_file():
        raise ValueError(f"Python 3.13 路径无效：{python_path}")
    if not npm_path.is_file():
        raise ValueError(f"npm 路径无效：{npm_path}")
    if not nginx_path.is_file():
        raise ValueError(f"Nginx 路径无效：{nginx_path}")
    if any(deploy_dir.is_relative_to(PROJECT_ROOT / folder) for folder in ("Platform", "Demo")):
        raise ValueError("部署目录请选用 Deploy 或其他部署专用目录，避开 Platform 和 Demo 源代码目录。")
    if int(cfg.get("port", 8080)) == int(cfg.get("backend_port", 8000)):
        raise ValueError("网页端口和后端端口不能相同。")
    backend_env = build_backend_env(cfg, vault_dir)
    if cfg.get("auto_init_db", True) and not cfg.get("pg_admin_password"):
        raise ValueError("已勾选自动初始化数据库，请填写 PostgreSQL 管理员密码。")

    save_config(deploy_dir, cfg)
    log(f"部署目标目录：{deploy_dir}")

    # 如果之前有服务在跑，先停掉
    if read_runtime_state(runtime_dir):
        stop_services(runtime_dir)

    base_env = os.environ.copy()
    base_env["PYTHONUTF8"] = "1"
    base_env["PYTHONIOENCODING"] = "utf-8"

    # 1. 创建或复用 Python 虚拟环境并安装后端依赖
    skip_deps = bool(cfg.get("skip_deps", False))
    if not venv_python.is_file():
        run_streamed([str(python_path), "-m", "venv", str(venv_dir)], PROJECT_ROOT, base_env, "创建独立 Python 虚拟环境 (Deploy/venv)")
        skip_deps = False
    if not skip_deps:
        run_streamed(
            [str(venv_python), "-m", "pip", "install", "-r", str(BACKEND_DIR / "requirements.txt")],
            PROJECT_ROOT,
            base_env,
            "安装后端 Python 依赖（首次较慢，请耐心等待）",
        )
    else:
        log("⏭ 已勾选跳过依赖安装，复用现有 Deploy/venv。")

    # 2. 自动初始化 PostgreSQL 角色和数据库（可选）
    if bool(cfg.get("auto_init_db", True)):
        init_postgres_db_with_venv(venv_python, cfg)

    # 3. 构建前端并部署到 Deploy/frontend
    if not (FRONTEND_DIR / "node_modules").is_dir():
        run_streamed([str(npm_path.resolve()), "ci", "--prefix", str(FRONTEND_DIR)], PROJECT_ROOT, base_env, "安装前端依赖 (npm ci)")
    run_streamed([str(npm_path.resolve()), "--prefix", str(FRONTEND_DIR), "run", "build"], PROJECT_ROOT, base_env, "构建前端静态页面 (npm run build)")

    dist_dir = FRONTEND_DIR / "dist"
    if not dist_dir.is_dir():
        raise RuntimeError(f"前端构建产物不存在：{dist_dir}")
    log(f"▶ 复制前端构建产物到 {frontend_deploy_dir} ...")
    if frontend_deploy_dir.exists():
        shutil.rmtree(frontend_deploy_dir)
    shutil.copytree(dist_dir, frontend_deploy_dir)

    # 4. 数据库迁移 (alembic upgrade head)
    vault_dir.mkdir(parents=True, exist_ok=True)
    run_streamed(
        [str(venv_python), "-m", "alembic", "-c", str(BACKEND_DIR / "alembic.ini"), "upgrade", "head"],
        BACKEND_DIR,
        backend_env,
        "执行数据库结构迁移 (alembic upgrade head)",
    )

    # 5. 初始化平台管理员（如果填写了管理员密码）
    admin_user = str(cfg.get("admin_username", "local-admin")).strip()
    admin_pass = str(cfg.get("admin_password", ""))
    if admin_user and admin_pass:
        admin_env = backend_env.copy()
        admin_env["STEP_PLATFORM_ADMIN_USERNAME"] = admin_user
        admin_env["STEP_PLATFORM_ADMIN_PASSWORD"] = admin_pass
        cli_cmd = [str(venv_python), "-m", "app.cli", "init-admin", "--username", admin_user]
        if bool(cfg.get("activate_default_rule", True)):
            cli_cmd.append("--activate-default-rule")
        run_streamed(cli_cmd, BACKEND_DIR, admin_env, f"初始化平台管理员 ({admin_user})")
    else:
        log("⏭ 未填写平台管理员密码，跳过初始化管理员步骤。")

    # 6. 启动 Nginx 和后端并探活
    return start_services_only(cfg)
