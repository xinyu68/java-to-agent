import asyncio
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.testclient import TestClient

app = FastAPI()


@app.get("/events", response_class=EventSourceResponse)
async def events() -> AsyncIterator[ServerSentEvent]:
    for number, word in enumerate(["找到", "两篇", "文档"], start=1):
        await asyncio.sleep(0.01)
        yield ServerSentEvent(event="chunk", id=str(number), data={"text": word})
    yield ServerSentEvent(event="done", data={"total": 3})


with TestClient(app) as client:
    response = client.get("/events")
    print(response.text)
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.count("event: chunk") == 3
    assert "event: done" in response.text
