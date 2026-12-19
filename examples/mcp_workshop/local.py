"""集成练习使用临时回环端口，退出时关闭 HTTP 服务和连接。"""
import asyncio
import socket
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from mcp import StdioServerParameters


def stdio():
    script = Path(__file__).resolve().parents[1] / "main_mcp.py"
    return StdioServerParameters(command=sys.executable, args=[str(script), "--stdio"])


@asynccontextmanager
async def endpoint(server):
    app = server.streamable_http_app(stateless_http=True, json_response=True)
    settings = uvicorn.Config(app, ws="none", log_level="error", timeout_graceful_shutdown=2)
    service = uvicorn.Server(settings)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        task = asyncio.create_task(service.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(12):
                while not service.started:
                    if task.done():
                        await task
                        raise RuntimeError("本机服务启动失败")
                    await asyncio.sleep(0.01)
            yield f"http://127.0.0.1:{port}/mcp"
        finally:
            service.should_exit = True
            await task
