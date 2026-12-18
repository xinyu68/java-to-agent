from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class State(TypedDict, total=False):
    order: str
    payment: str
    delivery: str
    report: str


graph = StateGraph(State)
graph.add_node("pay", lambda s: {"payment": "paid"})
graph.add_node("ship", lambda s: {"delivery": "timeout"})
graph.add_node("join", lambda s: {"report": s["payment"] + "/" + s["delivery"]})
for name in ("pay", "ship"):
    graph.add_edge(START, name)
graph.add_edge(["pay", "ship"], "join")
graph.add_edge("join", END)
print(graph.compile().invoke({"order": "A17"})["report"])
