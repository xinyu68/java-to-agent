"""API 负责确认任务已写入。任务执行由另一个进程负责。"""
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy import text

from agent.api import identity
from multi_case.graph import Batch

from .jobs import Conflict
from .telemetry import tracer, wire

Owner = Annotated[str, Depends(identity)]
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_-]{1,80}$")]


def public(row):
    if not row:
        raise HTTPException(404, "任务不可见")
    return {"task_id": row["id"], "status": row["status"], "version": row["version"],
            "attempt": row["attempt"], "results": row["results"], "receipts": row["receipts"],
            "trace_id": row["carrier"]["traceparent"].split("-")[1]}


def create_app(store, version="v1", telemetry=None, *, can_approve=None):
    app = FastAPI()
    telemetry = telemetry or tracer()

    @app.get("/health/live")
    def live():
        return {"live": True}

    @app.get("/health/ready")
    def ready():
        with store.engine.connect() as db:
            db.execute(text("SELECT 1 FROM investigation_jobs LIMIT 1"))
        return {"db": True}

    @app.post("/tasks", status_code=202)
    def submit(batch: Batch, user: Owner, key: Key):
        with telemetry.start_as_current_span("submit"):
            carrier = {}
            wire.inject(carrier)
            try:
                row = store.submit(user, key, batch.model_dump(), version, carrier)
            except Conflict:
                raise HTTPException(409, "该键已绑定其他请求") from None
            return public(row)

    @app.get("/tasks/{uid}")
    def get(uid: str, user: Owner):
        return public(store.get(user, uid))

    @app.post("/tasks/{uid}/{action}")
    def decide(uid: str, action: Literal["cancel", "approve"], user: Owner):
        # 每次请求重新查服务端授权。默认单店样本允许所有已认证的任务所有者审批。
        if action == "approve" and can_approve is not None and not can_approve(user):
            raise HTTPException(403, "当前身份无审批权限")
        try:
            return public(store.decide(user, uid, action))
        except Conflict:
            raise HTTPException(409, "当前任务不接受该操作") from None

    return app
