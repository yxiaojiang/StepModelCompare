"""运行平台本地运维命令。依赖既有数据库和鉴权配置，命令结束时释放数据库连接。"""

import argparse
from getpass import GetPassWarning, getpass
import os
import sys
import warnings

from sqlalchemy.exc import SQLAlchemyError

from app.auth.service import AuthService
from app.compare.rule import ComparisonRule
from app.config import Settings
from app.db.session import build_engine


class _Parser(argparse.ArgumentParser):
    """覆盖参数错误输出，避免误传到命令行的凭证出现在日志或控制台。"""

    def error(self, message):
        """丢弃可能带有秘密的 message，使用固定错误文案并以状态码 2 退出。"""
        self.print_usage(sys.stderr)
        self.exit(2, "命令参数无效，请参阅 --help。\n")


def main(argv: list[str] | None = None) -> int:
    """使用 argv 或命令行执行 init-admin，成功返回 0，参数和操作失败返回非零。"""
    parser = _Parser(prog="python -m app.cli", description="STEP 平台本地运维", allow_abbrev=False)
    commands = parser.add_subparsers(required=True, metavar="命令")
    command = commands.add_parser("init-admin", help="创建或提升指定系统管理员", allow_abbrev=False)
    command.add_argument("--username", help="用户名，省略时读取 STEP_PLATFORM_ADMIN_USERNAME 或交互输入")
    command.add_argument("--activate-default-rule", action="store_true", help="缺少生效全局规则时初始化默认规则")
    args = parser.parse_args(argv)
    try:
        settings = Settings()
        if settings.auth_pepper is None:
            print("请先配置平台鉴权密钥。", file=sys.stderr)
            return 1
        username = args.username if args.username is not None else os.environ.get("STEP_PLATFORM_ADMIN_USERNAME")
        if username is None:
            username = input("管理员用户名：")
        password = os.environ.get("STEP_PLATFORM_ADMIN_PASSWORD")
        if password is None:
            with warnings.catch_warnings():
                # 无法关闭回显时停止读取，避免密码出现在终端或自动化日志。
                warnings.simplefilter("error", GetPassWarning)
                password = getpass("管理员密码：")
                if password != getpass("再次输入密码："):
                    print("两次输入的密码不一致。", file=sys.stderr)
                    return 1
        rule = None
        if args.activate_default_rule:
            rule = ComparisonRule(weights={"D1": 10, "D2": 10, "D3": 10, "D4": 10, "D5": 40, "D6": 10, "D7": 10},
                                  max_refine_k=settings.max_refine_k)
        engine = build_engine(settings)
        try:
            result = AuthService(engine, settings.auth_pepper.get_secret_value()).initialize_admin(
                username.strip(), password, rule=rule,
            )
        finally:
            engine.dispose()
    except (EOFError, KeyboardInterrupt, GetPassWarning, SQLAlchemyError, ValueError):
        print("初始化管理员失败，请检查输入、鉴权配置与数据库迁移状态。", file=sys.stderr)
        return 1
    print({"created": "系统管理员已创建。", "promoted": "账号已提升，原凭证已失效。",
           "existing": "系统管理员已存在。"}[result])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
