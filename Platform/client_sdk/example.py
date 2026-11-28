"""演示客户端上传与对比。使用 HTTPX 流式发送文件，令牌只保留在本次运行的内存中。"""

import argparse
from contextlib import ExitStack
from getpass import GetPassWarning, getpass
import json
import os
from pathlib import Path
import re
import ssl
import sys
from time import monotonic, sleep
from urllib.parse import urlsplit
import warnings

import httpx


_COMPARE = "/api/v1/client/compare"
_BATCH = "/api/v1/client/models/batch-upload"


class ApiError(RuntimeError):
    """携带可安全输出的客户端错误说明，避免打印原始响应及鉴权头。"""


def _origin(value):
    url = urlsplit(value)
    if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
            or url.path not in ("", "/") or '?' in value or '#' in value or "\\" in value
            or any(character.isspace() or ord(character) < 32 for character in value)):
        raise ValueError("请输入只有协议、主机与端口的服务地址。")
    _ = url.port
    if url.scheme == "http" and url.hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("远程服务必须使用 HTTPS。")
    return value.rstrip("/")


def _check(response, *expected):
    if response.status_code not in expected:
        try:
            code = response.json().get("error_code")
        except (ValueError, AttributeError):
            code = None
        safe = " " + code if isinstance(code, str) and re.fullmatch("[A-Z][A-Z0-9_]{0,47}", code) else ""
        raise ApiError(f"请求失败，HTTP {response.status_code}{safe}。")
    data = response.json()
    if not isinstance(data, dict):
        raise ApiError("服务响应格式无效。")
    return data


def _upload(client, args):
    with ExitStack() as stack:
        files = [("files[]", (path.name, stack.enter_context(path.open("rb")), "application/octet-stream"))
                 for path in args.files]
        reply = client.post(_BATCH, files=files, params=_scope(args))
    return _check(reply, 202)


def _scope(args):
    return {"enterprise_id": args.enterprise_id} if args.enterprise_id else {}


def _compare(client, args):
    with args.file.open("rb") as stream:
        reply = client.post(_COMPARE, params=_scope(args), data={"mode": args.mode, "top_n": args.top_n},
                            files={"file": (args.file.name, stream, "application/octet-stream")})
    result = _check(reply, 200, 202)
    print(f"提交对比返回 HTTP {reply.status_code}。", file=sys.stderr)
    job_id = result.get("job_id")
    if type(job_id) is not int or job_id <= 0:
        raise ApiError("服务未返回有效任务编号。")
    job_path = f"{_COMPARE}/{job_id}"
    deadline = monotonic() + args.poll_timeout
    while reply.status_code == 202:
        # 只接受当前任务的相对地址，避免把令牌发送到其他站点或端点。
        if reply.headers.get("Location") != job_path:
            raise ApiError("服务返回了无效的轮询地址。")
        value = reply.headers.get("Retry-After", "1")
        delay = max(1, min(30, int(value))) if re.fullmatch("[0-9]{1,5}", value) else 1
        if monotonic() + delay >= deadline:
            raise ApiError(f"任务 {job_id} 轮询超时。服务会继续处理，请使用同账号查询该任务。")
        sleep(delay)
        reply = client.get(job_path, timeout=max(0.1, min(45, deadline - monotonic())))
        result = _check(reply, 200, 202)
        if result.get("job_id") != job_id:
            raise ApiError("服务返回了不匹配的任务编号。")
    if result.get("status") != "DONE":
        raise ApiError("服务未返回已完成状态。")
    choice = args.select_model_id
    if args.select_best:
        choice = (result.get("best_match") or {}).get("model_id")
        if choice is None:
            print("没有通过门禁的候选，未回传选择。", file=sys.stderr)
    if choice is not None:
        result["selection"] = _check(client.post(job_path + "/select", json={"model_id": choice}), 200)
    return result


def main() -> int:
    """执行一个上传或对比命令。凭证从环境变量或隐藏输入取得，失败时以非零状态退出。"""
    parser = argparse.ArgumentParser(description="STEP 客户端 API 示例")
    parser.add_argument("--origin", default="http://127.0.0.1:8080")
    parser.add_argument("--ca-file", type=Path, help="额外信任的 PEM CA 证书")
    parser.add_argument("--username", required=True)
    parser.add_argument("--enterprise-id", type=int, help="系统管理员可指定企业")
    actions = parser.add_subparsers(dest="action", required=True)
    upload = actions.add_parser("upload", help="批量上传到待审台账")
    upload.add_argument("files", nargs="+", type=Path)
    compare = actions.add_parser("compare", help="提交对比并读取结果")
    compare.add_argument("file", type=Path)
    compare.add_argument("--mode", choices=("hybrid", "async"), default="hybrid")
    compare.add_argument("--top-n", type=int, default=5)
    compare.add_argument("--poll-timeout", type=int, default=240)
    selection = compare.add_mutually_exclusive_group()
    selection.add_argument("--select-model-id", type=int)
    selection.add_argument("--select-best", action="store_true", help="回传本次首个通过门禁的候选")
    args = parser.parse_args()
    if args.action == "compare" and not 1 <= args.poll_timeout <= 3600:
        parser.error("--poll-timeout 须为 1 至 3600 秒")
    try:
        origin = _origin(args.origin)
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = os.environ.get("STEP_PLATFORM_CLIENT_PASSWORD") or getpass("平台密码：")
        tls = ssl.create_default_context()
        if args.ca_file:
            tls.load_verify_locations(cafile=args.ca_file)
        with httpx.Client(base_url=origin, timeout=45, follow_redirects=False, trust_env=False, verify=tls) as client:
            login = _check(client.post("/api/v1/auth/token", json={"username": args.username, "password": password}), 200)
            token = login.get("access_token")
            if not isinstance(token, str) or not token:
                raise ApiError("服务未返回令牌。")
            client.headers["Authorization"] = f"Bearer {token}"
            result = _upload(client, args) if args.action == "upload" else _compare(client, args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except ApiError as error:
        print(error, file=sys.stderr)
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, GetPassWarning, EOFError):
        print("客户端执行失败，请检查地址、TLS 证书、文件及隐藏输入。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
