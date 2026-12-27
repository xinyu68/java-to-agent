"""两个独立进程共用持久检查点，另用一张业务表计数，避免从最终状态倒推次数。"""
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from multi_labs.u20_recovery import State

CFG = {"configurable": {"thread_id": "A17-v1"}}


def increment(path, name):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS hits(name TEXT PRIMARY KEY, n INTEGER)")
        db.execute("INSERT INTO hits VALUES(?,1) ON CONFLICT(name) DO UPDATE SET n=n+1", (name,))
        return db.execute("SELECT n FROM hits WHERE name=?", (name,)).fetchone()[0]


# region parallel
def pipeline(saver, path, recorded):
    def payment(state):
        increment(path, "payment")
        return {"rows": ["paid"]}

    def delivery(state):
        if increment(path, "delivery") == 1:
            if not recorded.wait(10):
                raise TimeoutError("没有看到支付结果")
            raise ConnectionError("发放查询中断")
        return {"rows": ["empty"]}

    def report(state):
        if sorted(state["rows"]) != ["empty", "paid"]:
            raise ValueError("证据不全或重复")
        increment(path, "report")
        return {"rows": ["review"]}

    graph = StateGraph(State)
    for name, node in (("payment", payment), ("delivery", delivery), ("report", report)):
        graph.add_node(name, node)
    graph.add_edge(START, "payment")
    graph.add_edge(START, "delivery")
    graph.add_edge(["payment", "delivery"], "report")
    graph.add_edge("report", END)
    return graph.compile(checkpointer=saver)
# endregion parallel


# region reopen
def worker(root, phase):
    recorded = Event()
    with SqliteSaver.from_conn_string(str(root / "state.db")) as saver:
        app = pipeline(saver, root / "hits.db", recorded)
        if phase == "first":
            try:
                for change in app.stream({"rows": []}, CFG, stream_mode="updates"):
                    if "payment" in change:
                        recorded.set()
            except ConnectionError:
                print("第一进程", "支付返回", "发放中断")
                return
            raise AssertionError("没有触发预设断点")
        if not app.get_state(CFG).next:
            raise RuntimeError("没有待恢复分支")
        result = app.invoke(None, CFG)
        print("第二进程", sorted(result["rows"]))
# endregion reopen


def replay():
    with TemporaryDirectory() as name:
        for phase in ("first", "second"):
            proc = subprocess.run([sys.executable, "-X", "utf8", __file__, name, phase],
                                  encoding="utf-8", timeout=90, capture_output=True)
            if proc.returncode:
                raise RuntimeError(proc.stderr)
            print(proc.stdout.strip())
        with closing(sqlite3.connect(Path(name) / "hits.db")) as db:
            stats = dict(db.execute("SELECT name,n FROM hits ORDER BY name"))
            print(stats)
            return stats


if __name__ == "__main__":
    if len(sys.argv) == 3:
        worker(Path(sys.argv[1]), sys.argv[2])
    else:
        counts = replay()
        assert counts == {"payment": 1, "delivery": 2, "report": 1}
