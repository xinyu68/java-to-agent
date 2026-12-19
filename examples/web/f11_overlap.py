"""只在本进程模拟两个 ASGI 请求，不测真实网络吞吐。"""

import asyncio
import time
from contextlib import asynccontextmanager
from threading import Lock

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient


# region setup
def build():
    @asynccontextmanager
    async def life(app):
        app.state.ready = True
        try:
            yield
        finally:
            app.state.ready = False

    app = FastAPI(lifespan=life)
    history = []
    lock = Lock()

    def note(label):
        with lock:
            assert app.state.ready
            history.append(label)

    @app.get("/block")
    async def block():
        note("+")
        time.sleep(0.04)
        note("-")
        return "ok"

    @app.get("/cooperate")
    async def cooperate():
        note("+")
        await asyncio.sleep(0.04)
        note("-")
        return "ok"

    @app.get("/worker")
    def worker():
        note("+")
        time.sleep(0.04)
        note("-")
        return "ok"

    return app, history


# endregion setup


# region client
async def probe():
    app, history = build()
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for path in ("/block", "/cooperate", "/worker"):
                history.clear()
                start = time.perf_counter()
                results = await asyncio.gather(client.get(path), client.get(path))
                print(path, "".join(history), round((time.perf_counter() - start) * 1000), "ms")
                assert [r.json() for r in results] == ["ok", "ok"]
                if path == "/block":
                    assert history == list("+-+-")
                if path == "/cooperate":
                    assert history == list("++--")
    assert not app.state.ready


# endregion client


def verify():
    asyncio.run(probe())


if __name__ == "__main__":
    verify()
