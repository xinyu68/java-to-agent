"""一个并行分支抛异常后，用同一线程恢复，观察成功分支执行次数。"""
from collections import Counter
from operator import add
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    rows: Annotated[list[str], add]


def exercise():
    attempts = Counter()

    def trade(state):
        attempts["trade"] += 1
        return {"rows": ["paid"]}

    def delivery(state):
        attempts["delivery"] += 1
        if attempts["delivery"] == 1:
            raise ConnectionError("教学故障")
        return {"rows": ["empty"]}

    graph = StateGraph(State)
    for name, worker in [("trade", trade), ("delivery", delivery)]:
        graph.add_node(name, worker)
        graph.add_edge(START, name)
        graph.add_edge(name, END)
    app = graph.compile(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "case-A17-1"}}
    try:
        app.invoke({"rows": []}, cfg)
    except ConnectionError:
        print("连接中断，尚无完整结论")
    else:
        raise AssertionError("未触发教学故障")
    result = app.invoke(None, cfg)
    return sorted(result["rows"]), attempts["trade"], attempts["delivery"]


if __name__ == "__main__":
    rows, paid, delivery = exercise()
    print(rows)
    print("支付执行", paid, "发放执行", delivery)
