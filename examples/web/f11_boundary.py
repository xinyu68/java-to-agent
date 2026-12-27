"""同一预览端点的四条路径。合成下游，ASGI 2.3 请求直接交给 FastAPI。"""

import asyncio
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse


# region endpoint
def application(marks):
    app = FastAPI()

    @app.get("/preview")
    async def preview(limit: Annotated[int, Query(ge=1, le=3)],
                      mode: Literal["normal", "slow", "pause"] = "normal"):
        marks.append("entered")
        try:
            async with asyncio.timeout(0 if mode == "slow" else 2):
                marks.append("read")
                await asyncio.sleep(0)
                count = min(limit, 2)
        except TimeoutError:
            marks.append("timeout")
            raise HTTPException(504, "预览超时") from None

        async def stream():
            try:
                yield f"event: count\ndata: {count}\n\n"
                if mode == "pause":
                    await asyncio.Event().wait()
                yield "event: done\ndata: ok\n\n"
            finally:
                marks.append("closed")

        return StreamingResponse(stream(), media_type="text/event-stream")

    return app
# endregion endpoint


# region simulate
async def request(limit, mode):
    marks = []
    first = asyncio.Event()
    app = application(marks)
    status = None
    opened = False

    async def receive():
        nonlocal opened
        if not opened:
            opened = True
            return {"type": "http.request", "body": b"", "more_body": False}
        if mode == "pause":
            await first.wait()
            return {"type": "http.disconnect"}
        await asyncio.Event().wait()

    async def send(message):
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
        elif message.get("body", b"").startswith(b"event:"):
            name = message["body"].splitlines()[0].decode().split()[1]
            marks.append(name)
            first.set()

    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
        "method": "GET", "path": "/preview", "scheme": "http",
        "query_string": f"limit={limit}&mode={mode}".encode(), "headers": [],
    }
    await asyncio.wait_for(app(scope, receive, send), timeout=5)
    return status, marks
# endregion simulate


def verify():
    for limit, mode, status, trace in [
        (0, "normal", 422, ""),
        (2, "slow", 504, "entered read timeout"),
        (2, "pause", 200, "entered read count closed"),
        (2, "normal", 200, "entered read count done closed"),
    ]:
        actual, marks = asyncio.run(request(limit, mode))
        print(limit, mode, actual, *marks)
        assert (actual, marks) == (status, trace.split())


if __name__ == "__main__":
    verify()
