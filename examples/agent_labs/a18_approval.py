from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict
from unittest.mock import Mock

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from agent.domain import ANSWERS, execute
from agent.flow import build, config, initial


# region review
class State(TypedDict, total=False):
    order: str
    result: str


def review(state):
    print("进入复核节点")
    answer = interrupt({"order": state["order"], "question": "允许建单吗"})
    return {"result": "允许" if answer == "approve" else "拒绝"}


g = StateGraph(State)
g.add_node("review", review)
g.add_edge(START, "review")
g.add_edge("review", END)


def reenter():
    graph = g.compile(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "a17"}}
    paused = graph.invoke({"order": "A17"}, cfg)
    print(paused["__interrupt__"][0].value)
    print(graph.invoke(Command(resume="reject"), cfg)["result"])
# endregion review


# region recheck
def simulate(latest):
    delivery = "empty"
    reads = []
    writer = Mock()

    def observer(state):
        name = state["action"]
        if name == "query_delivery":
            value = delivery
            reads.append(value)
        else:
            value = execute(state["owner"], state["order"], name)
        return {"facts": {**state["facts"], name: value}}

    with TemporaryDirectory() as folder:
        app = build(InMemorySaver(), Path(folder) / "tickets.db", writer=writer, observer=observer)
        cfg = config("t1")
        first = app.invoke(initial("t1", "alice", "A17", 20), cfg)
        assert first["status"] == "review" and app.get_state(cfg).interrupts
        delivery = latest
        result = app.invoke(Command(resume="approve"), cfg)
        return reads, result["status"], writer.call_count
# endregion recheck


if __name__ == "__main__":
    reenter()
    for value in ("sent", "empty", "timeout"):
        trace, status, count = simulate(value)
        print(trace, status, "写入调用", count, ANSWERS[status])
