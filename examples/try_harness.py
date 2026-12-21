"""A17 的长任务控制器。SQLite 记录预算和证据，两个独立进程接力。"""
import json
import sqlite3
from contextlib import closing
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory

from agent.domain import choices, execute, verdict

PLAN = "handbook-v1"


def seed(path, budget=5):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE job (
            id TEXT PRIMARY KEY, version TEXT, revision INTEGER, left_reads INTEGER,
            phase TEXT, facts TEXT, CHECK(left_reads >= 0)
        )""")
        db.execute("INSERT INTO job VALUES ('A17', ?, 0, ?, 'open', '{}')", (PLAN, budget))


def snapshot(path):
    with closing(sqlite3.connect(path)) as db:
        row = db.execute("SELECT revision, left_reads, phase, facts FROM job WHERE id='A17'").fetchone()
    return (*row[:3], json.loads(row[3]))


# region reserve
def reserve(path, revision):
    with closing(sqlite3.connect(path)) as db, db:
        cursor = db.execute("""
            UPDATE job SET left_reads=left_reads-1, revision=revision+1
            WHERE id='A17' AND version=? AND revision=? AND phase='open' AND left_reads>0
        """, (PLAN, revision))
        if cursor.rowcount != 1:
            raise RuntimeError("版本、预算或状态已经变化")
    return revision + 1
# endregion reserve


# region publish
def publish(path, revision, facts):
    status = "open" if choices(facts) else verdict(facts, 20)
    with closing(sqlite3.connect(path)) as db, db:
        cursor = db.execute("""
            UPDATE job SET phase=?, facts=?, revision=revision+1
            WHERE id='A17' AND version=? AND phase='open' AND revision=?
        """, (status, json.dumps(facts, ensure_ascii=False), PLAN, revision))
        if cursor.rowcount != 1:
            raise RuntimeError("迟到的结果不能覆盖新状态")
# endregion publish


def cancel(path):
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute("""
            UPDATE job SET phase='cancelled', revision=revision+1
            WHERE id='A17' AND phase='open'
        """).rowcount == 1


# region worker
def worker(path, stop_after_read=False):
    while True:
        rev, left, phase, facts = snapshot(path)
        if phase != "open" or not left:
            return
        tool = choices(facts)[0]
        token = reserve(path, rev)
        value = execute("alice", "A17", tool)
        if stop_after_read and tool == "query_payment":
            return  # 故障注入。读取完成，故意不提交这一条结果。
        publish(path, token, {**facts, tool: value})
# endregion worker


def demo():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "task.db"
        seed(path)
        for pause in (True, False):
            child = get_context("spawn").Process(target=worker, args=(path, pause))
            child.start()
            child.join()
            if child.exitcode:
                raise RuntimeError("工作进程异常")
            rev, left, phase, facts = snapshot(path)
            print(rev, left, phase, list(facts))
        assert phase == "review" and left == 0 and facts["search_rules"]["id"] == "A1"


if __name__ == "__main__":
    demo()
