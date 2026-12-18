from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    count: int


g = StateGraph(State)
g.add_node("inc", lambda s: {"count": s["count"] + 1})
g.add_edge(START, "inc")
g.add_edge("inc", END)
cfg = {"configurable": {"thread_id": "a17"}}
with TemporaryDirectory() as folder:
    path = str(Path(folder) / "progress.db")
    with SqliteSaver.from_conn_string(path) as saver:
        print(g.compile(checkpointer=saver).invoke({"count": 0}, cfg))
    with SqliteSaver.from_conn_string(path) as saver:
        graph = g.compile(checkpointer=saver)
        print(graph.get_state(cfg).values)
        print(graph.get_state({"configurable": {"thread_id": "other"}}).values)
