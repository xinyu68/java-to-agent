from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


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
graph = g.compile(checkpointer=InMemorySaver())
cfg = {"configurable": {"thread_id": "a17"}}
paused = graph.invoke({"order": "A17"}, cfg)
print(paused["__interrupt__"][0].value)
print(graph.invoke(Command(resume="reject"), cfg)["result"])
