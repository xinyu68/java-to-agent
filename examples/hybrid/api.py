"""合成身份和固定内部标记只适合回环实验。部署前替换为认证和服务授权。"""
import asyncio
from contextlib import asynccontextmanager, suppress
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field

from agent.api import identity
from multi_case.graph import Batch
from production.api import Key, public
from production.jobs import Conflict
from production.telemetry import tracer, wire

from .worker import tick


def authenticated(x_demo_key: Annotated[str, Header()]):
    return identity(x_demo_key)


def internal(x_lab_caller: Annotated[str | None, Header()] = None):
    if x_lab_caller != "business":
        raise HTTPException(403, "仅供教学业务服务回调")


User = Annotated[str, Depends(authenticated)]
Ticket = Annotated[str, Field(min_length=1, max_length=90, pattern=r"^T-[A-Za-z0-9-]+$")]


class Proof(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receipts: list[Ticket] = Field(min_length=1, max_length=8)


def create_app(store, java=None, telemetry=None):
    telemetry = telemetry or tracer()

    async def consume():
        while True:
            state = await tick(store, java, telemetry)
            await asyncio.sleep(0.2 if state == "IDLE" else 0)

    @asynccontextmanager
    async def lifespan(app):
        worker = asyncio.create_task(consume()) if java else None
        try:
            yield
        finally:
            if worker:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker

    app = FastAPI(lifespan=lifespan)

    @app.exception_handler(Conflict)
    async def on_conflict(request, exc):
        return JSONResponse({"detail": "请求内容或任务状态冲突"}, status_code=409)

    @app.post("/tasks", status_code=202)
    def submit(batch: Batch, user: User, key: Key, request: Request):
        ctx = wire.extract(dict(request.headers))
        with telemetry.start_as_current_span("submit", context=ctx):
            carrier = {}
            wire.inject(carrier)
            return public(store.submit(user, key, batch.model_dump(), "hybrid", carrier))

    @app.get("/tasks/{uid}")
    def get(uid: str, user: User):
        return public(store.get(user, uid))

    @app.post("/tasks/{uid}/cancel")
    def cancel(uid: str, user: User):
        return public(store.decide(user, uid, "cancel"))

    @app.post("/tasks/{uid}/reserve", dependencies=[Depends(internal)])
    def reserve(uid: str, user: User):
        return public(store.approve(user, uid))

    @app.post("/tasks/{uid}/approve", dependencies=[Depends(internal)])
    def confirm(uid: str, proof: Proof, user: User):
        return public(store.approve(user, uid, proof.receipts))

    @app.get("/tasks/{uid}/events", response_class=EventSourceResponse)
    async def events(uid: str, user: User, first: Annotated[dict, Depends(get)]):
        row = first
        last = None
        # 最多观察约 4 秒。重新连接读取最新快照，关闭页面不会取消任务。
        for _ in range(40):
            marker = (row["status"], row["attempt"], len(row["results"]))
            if marker != last:
                yield ServerSentEvent(event="status", data=row)
                last = marker
            if row["status"] not in ("QUEUED", "RUNNING"):
                return
            await asyncio.sleep(0.1)
            row = await asyncio.to_thread(get, uid, user)

    return app
