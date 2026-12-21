"""两个进程共享代码，各有自己的数据库和认证范围。仅绑定本机回环。"""
from datetime import date

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .ledger import Ledger, task
from .protocol import (
    CARD,
    DONE,
    MEDIA,
    VERSION,
    WAIT,
    Envelope,
    Fault,
    cancel,
    card,
    client,
    discover,
    send,
)


def decide(day):
    # 课堂快照假定承诺日在当地时间的当天结束，核对日固定为 2026-06-01。
    try:
        promised = date.fromisoformat(day)
    except ValueError:
        raise Fault("INVALID_DATE") from None
    if day != promised.isoformat():
        raise Fault("INVALID_DATE")
    return "A2 转人工核查" if promised < date(2026, 6, 1) else "A2 等待约定日结束"


def error(reason, code):
    status = {400: "INVALID_ARGUMENT", 401: "UNAUTHENTICATED", 404: "NOT_FOUND"}[code]
    detail = []
    if reason in {"TASK_NOT_FOUND", "TASK_NOT_CANCELABLE", "VERSION_NOT_SUPPORTED"}:
        if code == 400:
            status = "FAILED_PRECONDITION"
        detail.append({"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason,
                       "domain": "a2a-protocol.org"})
    return JSONResponse({"error": {"code": code, "status": status,
                                   "message": reason, "details": detail}},
                        status_code=code, media_type=MEDIA)


def identity(request, principals):
    token = request.headers.get("authorization", "")
    owner = principals.get(token)
    if owner is None:
        raise Fault("UNAUTHENTICATED", 401)
    if request.headers.get("A2A-Version") != VERSION:
        raise Fault("VERSION_NOT_SUPPORTED")
    return owner


# region delegate
def relay(db, row, action, peer, service_key):
    current = db.move(row, "inflight")
    try:
        with client() as http:
            if row["phase"] == "confirm":
                origin = discover(http, peer, "policy")
                child = send(http, origin, service_key, "预售")
                prompt = child["status"]["message"]["parts"][0]["text"]
                if child["status"]["state"] != WAIT or prompt != "请补充约定发货日 YYYY-MM-DD":
                    raise ValueError("专员返回意外问题")
                return db.move(current, "date", child=child)
            child = {"id": row["remote_id"], "contextId": row["remote_context"]}
            if action is None:
                cancel(http, peer, service_key, child)
                return db.move(current, "stopped")
            result = send(http, peer, service_key, action, child)
            answer = result["artifacts"][0]["parts"][0]["text"]
            if result["status"]["state"] != DONE or answer != decide(action):
                raise ValueError("交付件与条件不符")
            return db.move(current, "done", answer=answer)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        # 出站操作可能成功。保留失败痕迹供人工核对，避免当成从未发送而自动重放。
        return db.move(current, "uncertain")
# endregion delegate


def build(role, origin, peer, path, principals, service_key=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    db = Ledger(path)
    tokens = {"Bearer " + secret: who for secret, who in principals.items()}

    @app.exception_handler(Fault)
    async def fault_handler(request, exc):
        return error(exc.reason, exc.code)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request, exc):
        return error("INVALID_MESSAGE", 400)

    @app.get(CARD)
    def describe():
        return card(role, origin)

    def start(owner, message, text):
        if message.contextId is not None:
            raise Fault("UNSUPPORTED_CONTEXT")
        if role == "trade":
            # 课堂快照只有 Alice 的 P40 符合“预售、已付、发放查空”。
            if (owner, text) != ("alice", "P40"):
                raise Fault("ORDER_UNAVAILABLE")
            phase = "confirm"
        else:
            if (owner, text) != ("trade", "预售"):
                raise Fault("UNSUPPORTED_HANDOFF")
            # 反向读取对方公开能力。鉴权独立完成，卡片不承担身份证明。
            with client() as http:
                discover(http, peer, "trade")
            phase = "date"
        ident = db.create(owner, message.messageId, phase)
        return db.get(owner, ident)

    # region advance
    def advance(row, message, text):
        if message.contextId is not None and message.contextId != row["context"]:
            raise Fault("CONTEXT_MISMATCH")
        if text == "转交" and row["phase"] == "confirm":
            return relay(db, row, text, peer, service_key)
        if text == "转交" or row["phase"] != "date":
            raise Fault("STALE_TURN")
        answer = decide(text)
        if role == "policy":
            return db.move(row, "done", answer=answer)
        return relay(db, row, text, peer, service_key)
    # endregion advance

    @app.post("/message:send")
    def accept(request: Request, body: Envelope):
        owner = identity(request, tokens)
        message = body.message
        text = message.parts[0].text
        if message.taskId is None:
            row = start(owner, message, text)
        else:
            row = advance(db.get(owner, message.taskId), message, text)
        return JSONResponse({"task": task(row)}, media_type=MEDIA)

    @app.get("/tasks/{ident}")
    def get(request: Request, ident: str):
        row = db.get(identity(request, tokens), ident)
        return JSONResponse(task(row), media_type=MEDIA)

    @app.post("/tasks/{ident}:cancel")
    def stop(request: Request, ident: str):
        row = db.get(identity(request, tokens), ident)
        if row["phase"] not in {"confirm", "date"}:
            raise Fault("TASK_NOT_CANCELABLE")
        if row["remote_id"]:
            row = relay(db, row, None, peer, service_key)
            if row["phase"] != "stopped":
                raise Fault("TASK_NOT_CANCELABLE")
        else:
            row = db.move(row, "stopped")
        return JSONResponse(task(row), media_type=MEDIA)

    return app
