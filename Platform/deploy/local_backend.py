"""运行仿真后端并接收本机停止标记。依赖 Uvicorn，队列随 ASGI 生命周期启动和停止。"""

import argparse
import asyncio
from pathlib import Path

import uvicorn


async def _serve(port, stop_file):
    server = uvicorn.Server(uvicorn.Config(
        "app.main:app", host="127.0.0.1", port=port, workers=1,
        proxy_headers=True, forwarded_allow_ips="127.0.0.1", access_log=False,
        timeout_graceful_shutdown=35,
    ))

    async def stop_on_request():
        while not stop_file.exists():
            await asyncio.sleep(0.25)
        server.should_exit = True

    watcher = asyncio.create_task(stop_on_request())
    try:
        await server.serve()
    finally:
        watcher.cancel()


def main() -> None:
    """读取后端端口和受控停止文件，托管服务至退出。参数错误由 argparse 报告。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("port", type=int)
    parser.add_argument("stop_file", type=Path)
    args = parser.parse_args()
    asyncio.run(_serve(args.port, args.stop_file))


if __name__ == "__main__":
    main()
