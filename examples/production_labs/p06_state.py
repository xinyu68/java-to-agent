"""用状态和版本号一起约束迁移，拒绝过期写入。"""
import sqlite3
from contextlib import closing

NEXT = {
    "QUEUED": {"RUNNING", "CANCELLED"},
    "RUNNING": {"WAITING_APPROVAL", "SUCCEEDED", "FAILED", "CANCELLED"},
    "WAITING_APPROVAL": {"RUNNING", "CANCELLED"},
}


def move(db, task_id, previous, version, target):
    if target not in NEXT.get(previous, set()):
        raise ValueError("非法迁移")
    with db:
        result = db.execute(
            "UPDATE tasks SET state=?, version=version+1 "
            "WHERE id=? AND state=? AND version=?",
            (target, task_id, previous, version),
        )
    return result.rowcount == 1


def show(db):
    return db.execute("SELECT state, version FROM tasks WHERE id='J1'").fetchone()


if __name__ == "__main__":
    with closing(sqlite3.connect(":memory:")) as conn:
        with conn:
            conn.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY, state TEXT, version INTEGER)")
            conn.execute("INSERT INTO tasks VALUES ('J1', 'QUEUED', 0)")
        for target in ("RUNNING", "WAITING_APPROVAL", "RUNNING"):
            before, rev = show(conn)
            print(target, move(conn, "J1", before, rev, target))
        print("旧请求", move(conn, "J1", "RUNNING", 1, "SUCCEEDED"))
        print("新请求", move(conn, "J1", "RUNNING", 3, "SUCCEEDED"))
        print(show(conn))
