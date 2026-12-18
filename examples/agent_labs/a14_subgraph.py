from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class Internal(TypedDict, total=False):
    id: str
    raw: int
    paid: bool


class Public(TypedDict, total=False):
    order: str
    paid: bool


sub = StateGraph(Internal)
sub.add_node("read", lambda s: {"raw": 200 if s["id"] == "A17" else 404})
sub.add_node("decode", lambda s: {"paid": s["raw"] == 200})
sub.add_edge(START, "read")
sub.add_edge("read", "decode")
sub.add_edge("decode", END)
payment = sub.compile()


def adapter(state):
    result = payment.invoke({"id": state["order"]})
    return {"paid": result["paid"]}


main = StateGraph(Public)
main.add_node("check", adapter)
main.add_edge(START, "check")
main.add_edge("check", END)
print(main.compile().invoke({"order": "A17"}))
