"""为课堂的 ASGI 应用分配临时回环端口。退出时等服务清理完再释放套接字。"""
import asyncio
import socket
from contextlib import asynccontextmanager

import uvicorn


@asynccontextmanager
async def local_http(make_app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        config = uvicorn.Config(
            make_app(base), log_level="error", access_log=False, ws="none"
        )
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("课堂服务未能启动")
                    await asyncio.sleep(0.01)
            yield base
        finally:
            server.should_exit = True
            await task
