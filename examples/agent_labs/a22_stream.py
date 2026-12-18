from typing import TypedDict

from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.testclient import TestClient
from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    status: str


g = StateGraph(State)
g.add_node("query", lambda s: {"status": "empty"})
g.add_node("check", lambda s: {"status": "wait"})
g.add_edge(START, "query")
g.add_edge("query", "check")
g.add_edge("check", END)
flow = g.compile()
app = FastAPI()


@app.get("/live", response_class=EventSourceResponse)
def live():
    for update in flow.stream({"status": "new"}, stream_mode="updates", version="v2"):
        for name, patch in update["data"].items():
            yield ServerSentEvent(event=name, data=patch["status"])


with TestClient(app) as client:
    for line in client.get("/live").text.splitlines():
        if line:
            print(line)
