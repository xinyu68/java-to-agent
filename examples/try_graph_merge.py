"""两个节点给同一类事实赋值。验证重复、冲突和异常边界。"""
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph


# region merge
def merge(old, delta):
    merged = dict(old)
    for key, value in delta.items():
        if key in merged and merged[key] != value:
            raise ValueError("同一观察编号出现冲突")
        merged[key] = value
    return merged


class State(TypedDict, total=False):
    observations: Annotated[dict[str, str], merge]
    conclusion: str
# endregion merge


def report(state):
    facts = state["observations"]
    if facts.get("pay:v1") == "paid" and facts.get("send:v1") == "sent":
        return {"conclusion": "delivered"}
    return {"conclusion": "unknown"}


# region graph
def build(second):
    graph = StateGraph(State)
    graph.add_node("payment", lambda s: {"observations": {"pay:v1": "paid"}})
    graph.add_node("other", lambda s: {"observations": second})
    graph.add_node("report", report)
    graph.add_edge(START, "payment")
    graph.add_edge(START, "other")
    graph.add_edge(["payment", "other"], "report")
    graph.add_edge("report", END)
    return graph.compile()
# endregion graph


if __name__ == "__main__":
    for sample in ({"send:v1": "sent"}, {"pay:v1": "paid"}, {"pay:v1": "unpaid"}):
        try:
            result = build(sample).invoke({"observations": {}})
            print(sorted(result["observations"]), result["conclusion"])
        except ValueError as exc:
            print("拒绝合并", exc)
