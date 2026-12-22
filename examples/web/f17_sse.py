import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import FastAPI, Header
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.testclient import TestClient

app = FastAPI()
words = ["找到", "两篇", "文档"]


@app.get("/events", response_class=EventSourceResponse)
async def events(
    last_event_id: Annotated[int, Header(ge=0, le=len(words))] = 0,
) -> AsyncIterator[ServerSentEvent]:
    for number, word in enumerate(words, start=1):
        if number <= last_event_id:
            continue
        await asyncio.sleep(0.01)
        yield ServerSentEvent(event="chunk", id=str(number), data={"text": word})
    yield ServerSentEvent(event="done", data={"total": len(words)})


if __name__ == "__main__":
    with TestClient(app) as client:
        response = client.get("/events")
        print(response.text)
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.text.count("event: chunk") == len(words)
        assert "event: done" in response.text
