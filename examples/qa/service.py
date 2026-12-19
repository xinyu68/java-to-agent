"""挂在第三篇文档服务上的两个问答接口。默认仅使用离线替身。"""
import asyncio
import logging
from contextlib import aclosing, asynccontextmanager

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.sse import EventSourceResponse, ServerSentEvent
from openai import APIConnectionError, OpenAIError, RateLimitError
from sqlalchemy.orm import Session

from shelf.app import create_app
from shelf.routes import User, require_document

from .answer import answer
from .offline import offline_client
from .protocol import Question

log = logging.getLogger("uvicorn.error")


def read_body(engine, user, doc_id):
    with Session(engine) as session:
        return require_document(doc_id, user, session).body


def build(database=None, factory=offline_client, timeout=15, *, model=None):
    app = create_app(database)
    offline = model is None

    @asynccontextmanager
    async def resources(app):
        async with factory() as client:
            app.state.model = client
            app.state.slots = asyncio.Semaphore(4)
            yield

    router = APIRouter(lifespan=resources)

    async def events(q, request, user):
        state = request.app.state
        rid = request.state.request_id

        async def lookup(doc_id):
            return await run_in_threadpool(read_body, state.engine, user, doc_id)

        try:
            async with asyncio.timeout(timeout), state.slots:
                for attempt in range(2):
                    sent = False
                    try:
                        result = answer(state.model, model or "demo", q, lookup)
                        async with aclosing(result) as source:
                            async for kind, data in source:
                                sent = True
                                if kind == "done":
                                    log.info("request=%s mock=%s done=%s", rid, offline, data)
                                yield kind, data
                        return
                    except RateLimitError:
                        if not offline or sent or attempt:
                            raise
                        await asyncio.sleep(0.1)
        except HTTPException as exc:
            code = exc.status_code
        except RateLimitError:
            code = 429
        except (APIConnectionError, TimeoutError):
            code = 504
        except (OpenAIError, ValueError):
            code = 502
        log.warning("request=%s failed=%s", rid, code)
        yield "failed", {"code": code}

    @router.post("/ask")
    async def ask(q: Question, request: Request, user: User):
        parts = []
        # 收到 done 后会提前返回，必须在本任务中关闭外层生成器并归还许可。
        async with aclosing(events(q, request, user)) as source:
            async for kind, data in source:
                if kind == "failed":
                    raise HTTPException(data["code"], "未取得完整回答")
                if kind == "chunk":
                    parts.append(data["text"])
                elif kind == "done":
                    return {"answer": "".join(parts), "mock": offline, **data}
        raise HTTPException(502, "未取得完整回答")

    @router.post("/ask/stream", response_class=EventSourceResponse)
    async def stream(q: Question, request: Request, user: User):
        async with aclosing(events(q, request, user)) as source:
            async for kind, data in source:
                yield ServerSentEvent(event=kind, data=data)

    app.include_router(router)
    return app
