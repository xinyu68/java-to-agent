"""小型 SSE 回放与 ASGI 断连实验，不依赖浏览器或定时 sleep。"""

import asyncio
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

# region replay
app = FastAPI()


@app.get("/events")
async def events(last_event_id: Annotated[int, Header(ge=0)] = 0):
    if last_event_id > 3:
        raise HTTPException(409, "游标超出日志")

    async def frames():
        yield ": ping\n\n"
        for index, token in enumerate(("你", "好", "！"), start=1):
            if index > last_event_id:
                yield f"id: {index}\ndata: {token}\n\n"

    return StreamingResponse(frames(), media_type="text/event-stream")


# endregion replay


# region cancel
async def disconnect():
    first = asyncio.Event()
    marks = []

    async def frames():
        try:
            yield b"data: 1\n\n"
            await asyncio.Event().wait()  # 模拟等待下一段模型输出
        finally:
            marks.append("closed")

    async def send(message):
        if message.get("body"):
            marks.append("first")
            first.set()

    async def receive():
        await first.wait()
        return {"type": "http.disconnect"}

    response = StreamingResponse(frames(), media_type="text/event-stream")
    scope = {"type": "http", "asgi": {"spec_version": "2.3"}}
    await asyncio.wait_for(response(scope, receive, send), timeout=2)
    return marks


# endregion cancel


def verify():
    with TestClient(app) as client:

        def resume(index):
            return client.get("/events", headers={"Last-Event-ID": str(index)})

        assert client.get("/events").text.count("id: ") == 3
        assert resume(2).text == ": ping\n\nid: 3\ndata: ！\n\n"
        assert resume(3).text == ": ping\n\n"
        assert resume(4).status_code == 409
        assert resume(-1).status_code == 422
    marks = asyncio.run(disconnect())
    print(*marks)
    assert marks == ["first", "closed"]


if __name__ == "__main__":
    verify()
