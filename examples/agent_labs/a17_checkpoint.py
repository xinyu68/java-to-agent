"""同一文件，三个已写入的线程和一个从未写入的线程。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt


class State(TypedDict):
    count: int
    manual: bool


def config(task):
    return {"configurable": {"thread_id": task}}


def inspect_threads(path):
    visits = []

    def inc(state):
        visits.append("inc")
        return {"count": state["count"] + 1}

    def review(state):
        visits.append("review")
        interrupt("是否完成复核？")
        return {}

    g = StateGraph(State)
    g.add_node("inc", inc)
    g.add_node("review", review)
    g.add_edge(START, "inc")
    g.add_conditional_edges("inc", lambda s: "review" if s["manual"] else END)
    g.add_edge("review", END)

    with SqliteSaver.from_conn_string(path) as saver:
        data = {"count": 0, "manual": False}
        # 仅 t0 设置执行前断点，保留尚未运行 inc 的快照。
        g.compile(checkpointer=saver, interrupt_before=["inc"]).invoke(data, config("t0"))
        graph = g.compile(checkpointer=saver)
        graph.invoke(data, config("t1"))
        graph.invoke({"count": 0, "manual": True}, config("t2"))

    before = len(visits)
    with SqliteSaver.from_conn_string(path) as saver:
        graph = g.compile(checkpointer=saver)
        for task in ("t0", "t1", "t2", "t3"):
            snap = graph.get_state(config(task))
            print(task, snap.values, snap.next, bool(snap.interrupts))
    print("节点进入次数", before, "->", len(visits))
    assert before == len(visits) == 3


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        inspect_threads(str(Path(folder) / "progress.db"))
