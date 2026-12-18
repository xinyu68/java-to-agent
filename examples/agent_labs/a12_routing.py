from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    facts: dict
    route: str


def plan(state):
    facts = state["facts"]
    if "payment" not in facts:
        return {"route": "payment"}
    if facts["payment"] == "paid" and "delivery" not in facts:
        return {"route": "delivery"}
    return {"route": "finish"}


def read(state):
    name = state["route"]
    value = {"payment": "paid", "delivery": "empty"}[name]
    return {"facts": {**state["facts"], name: value}}


graph = StateGraph(State)
graph.add_node("plan", plan)
graph.add_node("read", read)
graph.add_edge(START, "plan")
graph.add_conditional_edges("plan", lambda s: s["route"],
                            {"payment": "read", "delivery": "read", "finish": END})
graph.add_edge("read", "plan")
app = graph.compile()
for update in app.stream({"facts": {}}, {"recursion_limit": 8}, stream_mode="updates"):
    print(update)
