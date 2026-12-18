from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    status: str
    log: Annotated[list[str], add]


graph = StateGraph(State)
graph.add_node("pay", lambda s: {"status": "paid", "log": ["扣款成功"]})
graph.add_node("check", lambda s: {"status": "empty", "log": ["发放为空"]})
graph.add_edge(START, "pay")
graph.add_edge("pay", "check")
graph.add_edge("check", END)
print(graph.compile().invoke({"status": "new", "log": ["创建"]}))
