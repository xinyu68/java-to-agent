"""同一段会话里换订单。两个独立进程共用临时 SQLite，所有身份均为教学数据。"""
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from agent.domain import query_order
from agent.flow import build, config, initial


def switch(path, version, order):
    if query_order("alice", order) == "not_found":
        raise PermissionError("不可见")
    task = f"session7-v{version}"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS targets(rev INTEGER PRIMARY KEY,"
                   "task TEXT UNIQUE, order_id TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS accepted(task TEXT PRIMARY KEY, order_id TEXT)")
        db.execute("BEGIN IMMEDIATE")
        last, = db.execute("SELECT COALESCE(MAX(rev), 0) FROM targets").fetchone()
        if version != last + 1:
            raise ValueError("更新序号不连续")
        db.execute("INSERT INTO targets VALUES(?,?,?)", (version, task, order))
    return task


def current(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT task, order_id FROM targets ORDER BY rev DESC LIMIT 1").fetchone()


# region persist
def write_active(path, task):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        active = db.execute("SELECT task, order_id FROM targets ORDER BY rev DESC LIMIT 1").fetchone()
        bound = db.execute("SELECT order_id FROM ticket_targets WHERE task=?", (task,)).fetchone()
        if not active or active[0] != task or bound != (active[1],):
            raise ValueError("写入时目标已变")
        db.execute("INSERT INTO accepted VALUES(?,?) ON CONFLICT(task) DO NOTHING", active)
# endregion persist


# region resume
def respond(graph, path, task, decision):
    if current(path)[0] != task:
        return "expired"
    cfg = config(task)
    state = graph.get_state(cfg)
    if not state.interrupts:
        return state.values.get("status", "missing")
    return graph.invoke(Command(resume=decision), cfg)["status"]
# endregion resume


def entries(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT * FROM accepted ORDER BY task").fetchall()


def worker(path, phase):
    with SqliteSaver.from_conn_string(path) as saver:
        graph = build(saver, path, writer=write_active)
        if phase == "start":
            for version, order in enumerate(("A17", "A18"), 1):
                task = switch(path, version, order)
                result = graph.invoke(initial(task, "alice", order, 20), config(task))
                print(task, order, result["status"])
        else:
            old = respond(graph, path, "session7-v1", "approve")
            print(old, entries(path))
            for _ in range(2):
                result = respond(graph, path, "session7-v2", "approve")
                print(result, entries(path))


def replay():
    with TemporaryDirectory() as root:
        path = str(Path(root) / "teaching.db")
        for phase in ("start", "resume"):
            result = subprocess.run([sys.executable, "-X", "utf8", __file__, path, phase],
                                    encoding="utf-8", check=True, capture_output=True, timeout=90)
            print(result.stdout.strip())
        return entries(path)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        worker(*sys.argv[1:])
    else:
        assert replay() == [("session7-v2", "A18")]
