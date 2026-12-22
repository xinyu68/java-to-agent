"""父图只接收业务结论，子图对内保留原始业务码。"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class Internal(TypedDict, total=False):
    id: str
    raw: int
    payment: str


class Public(TypedDict, total=False):
    order: str
    payment: str
    route: str


def status_of(data):
    return {1: "paid", 2: "unpaid"}.get(data["raw"], "unknown")


def build(fetch):
    def read(state):
        data = fetch(state["id"])
        # 在边界上检查必填字段，避免空更新被当成查询超时。
        return {"raw": data["raw"]}

    sub = StateGraph(Internal)
    sub.add_node("read", read)
    sub.add_node("decode", lambda s: {"payment": status_of(s)})
    sub.add_edge(START, "read")
    sub.add_edge("read", "decode")
    sub.add_edge("decode", END)
    payment = sub.compile()

    def adapter(state):
        try:
            result = payment.invoke({"id": state["order"]})
        except TimeoutError:
            return {"payment": "unknown"}
        return {"payment": result["payment"]}

    main = StateGraph(Public)
    main.add_node("check", adapter)
    main.add_node("delivery", lambda s: {"route": "check_delivery"})
    main.add_node("stop", lambda s: {"route": "stop_unpaid"})
    main.add_node("verify", lambda s: {"route": "manual_check"})
    main.add_edge(START, "check")
    main.add_conditional_edges("check", lambda s: s["payment"],
                               {"paid": "delivery", "unpaid": "stop", "unknown": "verify"})
    for name in ("delivery", "stop", "verify"):
        main.add_edge(name, END)
    return payment, main.compile()


def timeout(order):
    raise TimeoutError(order)


if __name__ == "__main__":
    for reader in (lambda order: {"raw": 1}, lambda order: {"raw": 2}, timeout):
        child, parent = build(reader)
        print(parent.invoke({"order": "A17"}))
    try:
        build(lambda order: {})[1].invoke({"order": "A17"})
    except KeyError as exc:
        print("缺少字段", exc)
