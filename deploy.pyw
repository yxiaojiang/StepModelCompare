#! python3.13
"""Windows 桌面部署面板，双击即可运行。

使用 Tkinter 绘制窗口，用线程池执行 DeployActions 中的本地部署操作。
面板负责收集配置和展示日志，退出时由已启动的服务进程继续提供平台工作台。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import ctypes
from ctypes import wintypes
from hashlib import sha256
import logging
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import secrets
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

from Tools.Scripts import DeployActions as deploy


TITLE = "STEP 平台部署"
TEXT = "#182131"
MUTED = "#46566D"
SUCCESS = "#17633F"
ERROR = "#9A2B20"

DEFAULTS = {
    "python_path": "",
    "npm_path": "",
    "nginx_path": "",
    "deploy_dir": str(deploy.DEFAULT_DEPLOY_DIR),
    "vault_dir": str(deploy.DEFAULT_DEPLOY_DIR / "vault"),
    "runtime_dir": str(deploy.DEFAULT_DEPLOY_DIR / "runtime"),
    "db_host": "127.0.0.1",
    "db_port": 5432,
    "db_name": "step_local",
    "db_user": "step_local",
    "db_password": "",
    "pg_admin_user": "postgres",
    "pg_admin_password": "",
    "port": 8080,
    "backend_port": 8000,
    "body_limit": 256000000,
    "auth_pepper": "",
    "jwt_secret": "",
    "admin_username": "local-admin",
    "admin_password": "",
}
PASSWORD_FIELDS = {"db_password", "pg_admin_password", "admin_password"}


class LogQueueHandler(logging.Handler):
    """把部署日志交给线程安全队列，由 Tk 主线程显示，随面板创建和关闭。"""

    def __init__(self, queue: SimpleQueue[str]) -> None:
        """使用 queue 接收格式化后的日志行，无返回值。"""
        super().__init__()
        self._queue = queue
        self.setFormatter(logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        """将日志 record 格式化并入队，无返回值。"""
        self._queue.put(self.format(record))


class DeploymentPanel:
    """管理桌面表单、按钮和状态；Tk 主线程依次收取后台任务的结果与日志。"""

    def __init__(self, root: tk.Tk) -> None:
        """在 root 中建立窗口并读取已有设置，初始化失败时抛出异常。"""
        self._root = root
        saved = deploy.load_saved_config(deploy.DEFAULT_DEPLOY_DIR)
        self._fields = {
            name: tk.StringVar(root, value=str(saved.get(name) or default))
            for name, default in DEFAULTS.items()
        }
        for name in PASSWORD_FIELDS:
            self._fields[name].set("")
        for name in ("auth_pepper", "jwt_secret"):
            if not self._fields[name].get():
                self._fields[name].set(secrets.token_hex(32))
        self._auto_db = tk.BooleanVar(root, value=not bool(saved))
        self._activate_rule = tk.BooleanVar(root, value=bool(saved.get("activate_default_rule", True)))
        self._skip_deps = tk.BooleanVar(root, value=False)
        self._environment = {}
        self._origin = ""
        self._future = None
        self._on_done = None
        self._job_name = ""
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="deploy")
        self._messages: SimpleQueue[str] = SimpleQueue()
        self._log_handler = LogQueueHandler(self._messages)
        self._build()
        deploy.LOGGER.addHandler(self._log_handler)
        deploy.LOGGER.setLevel(logging.INFO)
        self._root.protocol("WM_DELETE_WINDOW", self._close)
        self._root.after(90, self._poll)
        self._detect_environment()

    def _build(self) -> None:
        self._root.title(TITLE)
        self._root.geometry("1000x730")
        self._root.minsize(780, 610)
        panel = ttk.Frame(self._root, padding=(22, 16))
        panel.pack(expand=True, fill="both")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(5, weight=1)
        style = ttk.Style(self._root)
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 19, "bold"), foreground=TEXT)
        style.configure("Section.TLabel", font=("Microsoft YaHei UI", 10, "bold"), foreground=TEXT)
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Success.TLabel", foreground=SUCCESS)
        style.configure("Error.TLabel", foreground=ERROR)
        style.configure("TNotebook.Tab", padding=(14, 7))
        style.configure("TButton", padding=(10, 5))
        style.configure("Deploy.TButton", font=("Microsoft YaHei UI", 9, "bold"))

        header = ttk.Frame(panel)
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text=TITLE, style="Title.TLabel").pack(side="left")
        self._detect_button = ttk.Button(header, text="重新检测环境", command=self._detect_environment)
        self._detect_button.pack(side="right")

        summary = ttk.Frame(panel)
        summary.grid(row=1, column=0, sticky="ew", pady=(12, 12))
        for index, (key, label) in enumerate((
            ("python", "Python 3.13"), ("npm", "Node.js / npm"),
            ("postgres", "PostgreSQL"), ("nginx", "Nginx"),
        )):
            summary.columnconfigure(index, weight=1, uniform="environment")
            part = ttk.Frame(summary, padding=(0, 0, 10, 0))
            part.grid(row=0, column=index, sticky="nsew")
            ttk.Label(part, text=label, style="Section.TLabel").pack(anchor="w")
            value = ttk.Label(part, text="等待检测", style="Muted.TLabel")
            value.pack(anchor="w", fill="x")
            value.bind("<Configure>", lambda event, widget=value: widget.configure(wraplength=event.width))
            self._environment[key] = value

        tabs = ttk.Notebook(panel)
        tabs.enable_traversal()
        tabs.grid(row=2, column=0, sticky="ew")
        paths = self._tab(tabs, "软件与目录")
        self._entry(paths, 0, "Python 3.13", "python_path", browse="file")
        self._entry(paths, 1, "npm", "npm_path", browse="file")
        self._entry(paths, 2, "Nginx", "nginx_path", browse="file")
        self._entry(paths, 3, "部署目录", "deploy_dir", browse="directory")
        self._entry(paths, 4, "模型库目录", "vault_dir", browse="directory")
        self._entry(paths, 5, "运行与日志目录", "runtime_dir", browse="directory")
        self._fields["deploy_dir"].trace_add("write", self._update_directories)
        ttk.Checkbutton(paths, text="复用已安装的后端依赖", variable=self._skip_deps).grid(
            row=6, column=1, sticky="w", pady=(5, 0),
        )

        database = self._tab(tabs, "数据库")
        self._entry(database, 0, "数据库地址", "db_host")
        self._entry(database, 1, "数据库端口", "db_port")
        self._entry(database, 2, "数据库名", "db_name")
        self._entry(database, 3, "应用数据库账号", "db_user")
        self._entry(database, 4, "应用数据库密码", "db_password")
        ttk.Checkbutton(database, text="自动创建应用角色和数据库", variable=self._auto_db, command=self._toggle_db).grid(
            row=5, column=1, sticky="w",
        )
        self._pg_inputs = (
            self._entry(database, 6, "PostgreSQL 管理员账号", "pg_admin_user"),
            self._entry(database, 7, "PostgreSQL 管理员密码", "pg_admin_password"),
        )
        self._toggle_db()

        access = self._tab(tabs, "平台设置")
        self._entry(access, 0, "网页端口 · Nginx", "port")
        self._entry(access, 1, "后端端口 · FastAPI", "backend_port")
        self._entry(access, 2, "上传上限（字节）", "body_limit")
        self._entry(access, 3, "鉴权密钥 · AUTH_PEPPER", "auth_pepper", generate=True)
        self._entry(access, 4, "令牌密钥 · JWT_SECRET", "jwt_secret", generate=True)
        self._entry(access, 5, "平台初始管理员账号", "admin_username")
        self._entry(access, 6, "平台初始管理员密码", "admin_password")
        ttk.Checkbutton(access, text="初始化管理员时激活默认比对规则", variable=self._activate_rule).grid(
            row=7, column=1, sticky="w",
        )

        actions = ttk.Frame(panel)
        actions.grid(row=3, column=0, sticky="ew", pady=(12, 8))
        self._buttons = [self._detect_button]
        for key, label in (
            ("deploy", "部署并启动"), ("start", "仅启动服务"),
            ("stop", "停止服务"), ("health", "健康检查"),
        ):
            button = ttk.Button(
                actions, text=label, command=lambda action=key: self._run_action(action),
                style="Deploy.TButton" if key == "deploy" else "TButton",
            )
            button.pack(side="left", padx=(0, 8))
            self._buttons.append(button)
        self._open_button = ttk.Button(actions, text="打开工作台", command=self._open_workbench, state="disabled")
        self._open_button.pack(side="right")

        status_bar = ttk.Frame(panel)
        status_bar.grid(row=4, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(status_bar, text="部署日志", style="Section.TLabel").pack(side="left", padx=(0, 12))
        self._status = ttk.Label(status_bar, text="准备检查环境", style="Muted.TLabel")
        self._status.pack(side="left", fill="x", expand=True)
        self._status.bind("<Configure>", lambda event: self._status.configure(wraplength=event.width))

        log_frame = ttk.Frame(panel)
        log_frame.grid(row=5, column=0, sticky="nsew")
        self._log = tk.Text(
            log_frame, wrap="word", height=6, width=1, relief="flat", state="disabled",
            padx=10, pady=8, font=("Consolas", 10), background="#142030",
            foreground="#E4EDF8", selectbackground="#305583", selectforeground="#FFFFFF",
            highlightthickness=1, highlightbackground="#C8D3E2", highlightcolor="#3266A3",
        )
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self._log.yview)
        self._log.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self._log.pack(side="left", fill="both", expand=True)

    def _tab(self, tabs, label):
        page = ttk.Frame(tabs, padding=(14, 9))
        page.columnconfigure(0, minsize=164)
        page.columnconfigure(1, weight=1)
        tabs.add(page, text=label)
        return page

    def _entry(self, page, row, label, name, *, browse=None, generate=False):
        ttk.Label(page, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=3)
        value = self._fields[name]
        entry = ttk.Entry(page, textvariable=value, show="•" if name in PASSWORD_FIELDS else "")
        entry.grid(row=row, column=1, sticky="ew", pady=3, ipady=2)
        if browse:
            ttk.Button(page, text="浏览…", command=lambda: self._browse(name, browse)).grid(
                row=row, column=2, padx=(8, 0), sticky="ew",
            )
        if generate:
            ttk.Button(page, text="重新生成", command=lambda: self._generate_secret(name)).grid(
                row=row, column=2, padx=(8, 0), sticky="ew",
            )
        return entry

    def _browse(self, name, browse):
        current = Path(self._fields[name].get().strip())
        if browse == "directory":
            folder = current if current.is_dir() else current.parent
            selected = filedialog.askdirectory(parent=self._root, initialdir=str(folder), mustexist=False)
        else:
            selected = filedialog.askopenfilename(
                parent=self._root, initialdir=str(current.parent),
                filetypes=[("程序", ("*.exe", "*.cmd", "*.bat")), ("所有文件", "*")],
            )
        if selected:
            self._fields[name].set(str(Path(selected)))

    def _generate_secret(self, name):
        if messagebox.askyesno(
            "重新生成密钥", "替换现有密钥可能影响已有账号或登录会话。确定重新生成？", parent=self._root,
        ):
            self._fields[name].set(secrets.token_hex(32))

    def _update_directories(self, *_args):
        value = self._fields["deploy_dir"].get().strip()
        if value:
            self._fields["vault_dir"].set(str(Path(value) / "vault"))
            self._fields["runtime_dir"].set(str(Path(value) / "runtime"))

    def _toggle_db(self):
        for entry in self._pg_inputs:
            entry.state(["!disabled" if self._auto_db.get() else "disabled"])

    def _config(self):
        cfg = {
            name: field.get() if name in PASSWORD_FIELDS else field.get().strip()
            for name, field in self._fields.items()
        }
        cfg.update(
            auto_init_db=self._auto_db.get(),
            activate_default_rule=self._activate_rule.get(),
            skip_deps=self._skip_deps.get(),
        )
        return cfg

    @staticmethod
    def _number(cfg, name, label, limit=None):
        try:
            value = int(cfg[name])
            if value > 0 and (limit is None or value <= limit):
                return value
        except ValueError:
            pass
        required = f"填写 1 到 {limit} 之间的整数" if limit else "填写正整数"
        raise ValueError(f"{label}请{required}。")

    def _detect_environment(self):
        cfg = self._config()
        try:
            db_port = self._number(cfg, "db_port", "数据库端口", 65535)
        except ValueError as exc:
            self._status.configure(text=str(exc), style="Error.TLabel")
            return
        runtime = deploy.get_runtime_dir(cfg)

        def inspect():
            return {
                "python": deploy.detect_python313(),
                "npm": deploy.detect_npm(),
                "postgres": deploy.detect_postgres(cfg["db_host"], db_port),
                "nginx": deploy.detect_nginx(),
            }, deploy.check_health(runtime)

        self._submit("检测环境", inspect, self._show_environment)

    def _show_environment(self, result):
        environment, health = result
        for name, details in environment.items():
            style = "Success.TLabel" if details["ok"] else "Error.TLabel"
            self._environment[name].configure(text=details["version"], style=style)
            field = self._fields.get(f"{name}_path")
            if field is not None and not field.get():
                field.set(details["path"])
        self._show_health(health, initial=True)

    def _run_action(self, action):
        cfg = self._config()
        if action in ("deploy", "start"):
            try:
                for name, label, maximum in (
                    ("db_port", "数据库端口", 65535), ("port", "网页端口", 65535),
                    ("backend_port", "后端端口", 65535), ("body_limit", "上传上限", None),
                ):
                    cfg[name] = self._number(cfg, name, label, maximum)
            except ValueError as exc:
                self._status.configure(text=str(exc), style="Error.TLabel")
                return
            self._origin = ""
            if action == "deploy":
                self._submit("部署并启动", lambda: deploy.full_deploy(cfg), self._show_health)
            else:
                self._submit("启动服务", lambda: deploy.start_services_only(cfg), self._show_health)
            return

        runtime = deploy.get_runtime_dir(cfg)
        if action == "stop":
            self._origin = ""
            self._submit("停止服务", lambda: deploy.stop_services(runtime), lambda _: self._show_stopped())
        else:
            self._submit("健康检查", lambda: deploy.check_health(runtime), self._show_health)

    def _show_stopped(self):
        self._status.configure(text="服务已停止。", style="Success.TLabel")

    def _show_health(self, result, *, initial=False):
        healthy = result["ok"]
        self._origin = str(result["origin"]) if healthy else ""
        style = "Success.TLabel" if healthy else ("Muted.TLabel" if initial else "Error.TLabel")
        self._status.configure(text=result["message"], style=style)
        if not initial:
            deploy.log(str(result["message"]))

    def _open_workbench(self):
        try:
            if webbrowser.open(self._origin):
                return
        except OSError:
            pass
        self._status.configure(text=f"请在浏览器访问 {self._origin}", style="Error.TLabel")

    def _submit(self, name, operation, on_done):
        if self._future is not None:
            return
        self._job_name = name
        self._on_done = on_done
        self._status.configure(text=f"正在{name}…", style="Muted.TLabel")
        self._set_busy(True)
        deploy.log(f"开始{name}")
        self._future = self._executor.submit(operation)

    def _set_busy(self, busy):
        for button in self._buttons:
            button.state(["disabled" if busy else "!disabled"])
        self._open_button.state(["!disabled" if self._origin and not busy else "disabled"])

    def _poll(self):
        lines = []
        while True:
            try:
                lines.append(self._messages.get_nowait())
            except Empty:
                break
        if lines:
            at_bottom = self._log.yview()[1] == 1.0
            self._log.configure(state="normal")
            self._log.insert("end", "\n".join(lines) + "\n")
            self._log.configure(state="disabled")
            if at_bottom:
                self._log.see("end")
        if self._future is not None and self._future.done():
            try:
                self._on_done(self._future.result())
            except Exception as exc:
                deploy.log(f"{self._job_name}失败：{exc}")
                self._status.configure(text=f"{self._job_name}失败，请查看部署日志。", style="Error.TLabel")
            finally:
                self._future = self._on_done = None
                self._set_busy(False)
        self._root.after(90, self._poll)

    def _close(self):
        if self._future is not None:
            self._status.configure(text=f"正在{self._job_name}，请等待完成后再关闭。", style="Muted.TLabel")
            return
        deploy.LOGGER.removeHandler(self._log_handler)
        self._log_handler.close()
        self._executor.shutdown(wait=False)
        self._root.destroy()


def main() -> None:
    """启动本项目的单实例部署窗口，退出时释放实例句柄。"""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    project_key = sha256(os.path.normcase(str(deploy.PROJECT_ROOT)).encode("utf-8")).hexdigest()
    # 按项目目录区分实例，避免两个窗口同时操作同一套部署文件。
    handle = kernel32.CreateMutexW(None, False, f"Local\\StepModelCompareDeploy-{project_key}")
    error = ctypes.get_last_error()
    if not handle or error == 183:
        notice = "当前项目的部署窗口已打开。" if error == 183 else "无法初始化部署窗口。"
        if handle:
            kernel32.CloseHandle(handle)
        ctypes.windll.user32.MessageBoxW(None, notice, TITLE, 0x40)
        return
    try:
        root = tk.Tk()
        DeploymentPanel(root)
        root.mainloop()
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, f"启动部署窗口失败：\n{exc}", TITLE, 0x10)
    finally:
        kernel32.CloseHandle(handle)


if __name__ == "__main__":
    main()
