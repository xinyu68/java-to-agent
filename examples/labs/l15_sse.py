from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.testclient import TestClient

app = FastAPI()


@app.post("/ask/stream", response_class=EventSourceResponse)
async def stream(broken: bool = False) -> AsyncIterator[ServerSentEvent]:
    yield ServerSentEvent(event="chunk", data={"text": "支持"})
    if broken:
        yield ServerSentEvent(event="failed", data={"code": 502})
        return
    yield ServerSentEvent(event="chunk", data={"text": "分页。"})
    yield ServerSentEvent(event="done", data={"total": 2})


with TestClient(app) as client:
    for broken in [False, True]:
        r = client.post("/ask/stream", params={"broken": broken})
        print(r.status_code, [s for s in r.text.splitlines() if s.startswith("event:")])
