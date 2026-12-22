"""单进程教学接口。课堂令牌只用于切换合成身份，不是登录系统。"""
import sqlite3
from contextlib import asynccontextmanager
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field

from .domain import ANSWERS
from .flow import build, config, initial


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order: str = Field(pattern=r"^[A-Z][0-9]{2}$")
    minute: int = Field(ge=0, le=59)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]


def identity(x_demo_key: Annotated[str, Header()] = "demo-a"):
    user = {"demo-a": "alice", "demo-b": "bob"}.get(x_demo_key)
    if user is None:
        raise HTTPException(401, "无效课堂令牌")
    return user


User = Annotated[str, Depends(identity)]


def present(s):
    return {"id": s["task"], "status": s["status"], "answer": ANSWERS[s["status"]],
            "evidence": s["facts"], "mode": "scripted"}


def make_app(path):
    lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        # 仅在本机使用。多线程共享连接的读写都经同一把锁。
        db = sqlite3.connect(path, check_same_thread=False)
        try:
            app.state.graph = build(SqliteSaver(db), path)
            yield
        finally:
            db.close()

    app = FastAPI(lifespan=lifespan, title="异常排查课堂")
    prefix = "/agent/tasks"

    # region tasks
    def lookup(task, owner):
        snap = app.state.graph.get_state(config(task))
        if not snap.values or snap.values["owner"] != owner:
            raise HTTPException(404, "没有可见任务")
        return snap

    @app.post(prefix, status_code=201)
    def create(q: Query, owner: User):
        task = uuid4().hex
        with lock:
            result = app.state.graph.invoke(initial(task, owner, q.order, q.minute), config(task))
            return present(result)

    @app.get(prefix + "/{task}")
    def get(task: str, owner: User):
        with lock:
            return present(lookup(task, owner).values)

    def decide(task, owner, decision):
        with lock:
            snap = lookup(task, owner)
            if not snap.interrupts or snap.values["status"] != "review":
                raise HTTPException(409, "任务不在待复核状态")
            updated = app.state.graph.invoke(Command(resume=decision), config(task))
            return present(updated)

    @app.post(prefix + "/{task}/resume")
    def resume(task: str, data: Decision, owner: User):
        return decide(task, owner, data.decision)
    # endregion tasks

    @app.post(prefix + "/{task}/cancel")
    def cancel(task: str, owner: User):
        return decide(task, owner, "cancel")

    @app.get(prefix + "/{task}/trace")
    def trace(task: str, owner: User):
        with lock:
            return lookup(task, owner).values["events"]

    @app.get(prefix + "/{task}/events", response_class=EventSourceResponse)
    def events(records: Annotated[list[dict], Depends(trace)],
               last_event_id: Annotated[int, Header(ge=0)] = 0):
        # 依赖在发送响应头前验证身份。只回放当前快照，不持锁等待客户端。
        for i, item in enumerate(records, 1):
            if i > last_event_id:
                yield ServerSentEvent(id=str(i), event=item["kind"], data=item)

    return app
