"""PyCharm 默认启动本机 API。另一个运行配置设置 LAB_ROLE=worker。"""
import asyncio
import os
import signal
from pathlib import Path
from threading import Event

import uvicorn

from production.api import create_app
from production.jobs import Store

ROOT = Path(__file__).resolve().parent


async def drain(store, cache, monitor, stop, *, after_save=None):
    from production.worker import tick

    while not stop.is_set():
        if await tick(store, cache, monitor, after_save=after_save) == "IDLE":
            await asyncio.sleep(0.25)


async def serve_jobs(store, url):
    from production.telemetry import tracer

    if url:
        from redis import Redis
        cache = Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
    else:
        from fakeredis import FakeRedis
        cache = FakeRedis(decode_responses=True)

    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    monitor = tracer()
    try:
        await drain(store, cache, monitor, stop)
    finally:
        cache.close()


if __name__ == "__main__":
    role = os.getenv("LAB_ROLE", "api")
    db_url = os.getenv("LAB_DATABASE_URL")
    if not db_url:
        data = ROOT / "data"
        data.mkdir(exist_ok=True)
        db_url = "sqlite:///" + (data / "production-lab.db").as_posix()
    store = Store(db_url)
    try:
        if role == "api":
            store.setup()
            app = create_app(store)
            uvicorn.run(app, host=os.getenv("LAB_HOST", "127.0.0.1"), port=8019,
                        timeout_graceful_shutdown=20, access_log=False)
        elif role == "worker":
            asyncio.run(serve_jobs(store, os.getenv("LAB_REDIS_URL")))
        else:
            raise ValueError("LAB_ROLE 必须为 api 或 worker")
    finally:
        store.engine.dispose()
