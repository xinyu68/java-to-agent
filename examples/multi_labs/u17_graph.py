"""先用两个本地角色验证路由。10:20 查询已经核实支付成功的普通订单。"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class Task(TypedDict, total=False):
    order: str
    delivery: str
    rule: str
    result: str


def investigate(state):
    return {"delivery": {"A17": "empty", "T30": "timeout", "D20": "sent"}[state["order"]]}


def route(state):
    return "specialist" if state["delivery"] == "empty" else "reviewer"


def specialist(state):
    return {"rule": "A1"}


def reviewer(state):
    if state["delivery"] == "sent":
        return {"result": "delivered"}
    if state["delivery"] == "empty" and state.get("rule") == "A1":
        return {"result": "review"}
    return {"result": "unknown"}


def build():
    graph = StateGraph(Task)
    graph.add_node("investigate", investigate)
    graph.add_node("specialist", specialist)
    graph.add_node("reviewer", reviewer)
    graph.add_edge(START, "investigate")
    graph.add_conditional_edges("investigate", route, ["specialist", "reviewer"])
    graph.add_edge("specialist", "reviewer")
    graph.add_edge("reviewer", END)
    return graph.compile()


if __name__ == "__main__":
    app = build()
    for order in ("A17", "T30", "D20"):
        for step in app.stream({"order": order}, stream_mode="updates", version="v1"):
            print(order, step)
