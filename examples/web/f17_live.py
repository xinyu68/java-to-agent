"""本机真实 HTTP。服务端只有收到客户端的首条确认，才会生成 done。"""

import asyncio
import socket
import threading
from contextlib import nullcontext
from time import monotonic, sleep

import httpx
import uvicorn
from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent


def observe(through=nullcontext):
    app = FastAPI()
    received = threading.Event()
    sent = threading.Event()

    @app.get("/events", response_class=EventSourceResponse)
    async def events():
        yield ServerSentEvent(event="chunk", id="1", data={"text": "找到"})
        if await asyncio.to_thread(received.wait, 5):
            sent.set()
            yield ServerSentEvent(event="done", data={"total": 1})

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/events"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        worker.start()
        try:
            limit = monotonic() + 5
            while not server.started:
                if monotonic() > limit or not worker.is_alive():
                    raise RuntimeError("本机服务未能启动")
                sleep(0.01)
            # 默认直连。生产工程篇可以传入一个临时反向代理，客户端逻辑保持不变。
            with through(url) as target, httpx.stream("GET", target, trust_env=False, timeout=8) as response:
                response.raise_for_status()
                event = ""
                for line in response.iter_lines():
                    if line.startswith("event: "):
                        event = line.removeprefix("event: ")
                    elif not line and event:
                        print(event, "已生成结束事件", sent.is_set())
                        if event == "chunk":
                            assert not sent.is_set()
                            received.set()
                        elif event == "done":
                            assert received.is_set() and sent.is_set()
                            return
                        event = ""
                raise RuntimeError("响应缺少结束事件")
        finally:
            received.set()
            server.should_exit = True
            worker.join()


if __name__ == "__main__":
    observe()
