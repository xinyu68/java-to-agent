"""相同任务允许重试，禁止更换订单。"""
import sqlite3
from contextlib import closing


def setup(db):
    db.execute("""CREATE TABLE tickets(
        receipt INTEGER PRIMARY KEY,
        task TEXT UNIQUE NOT NULL,
        order_id TEXT NOT NULL,
        note TEXT NOT NULL
    )""")


def submit(db, task, order, note):
    with db:
        cursor = db.execute(
            "INSERT INTO tickets(task, order_id, note) VALUES (?, ?, ?) ON CONFLICT(task) DO NOTHING",
            (task, order, note),
        )
        receipt, original = db.execute(
            "SELECT receipt, order_id FROM tickets WHERE task = ?", (task,)
        ).fetchone()
        if original != order:
            raise ValueError(f"{task} 已绑定 {original}，不能改为 {order}")
        return receipt, cursor.rowcount == 1


if __name__ == "__main__":
    with closing(sqlite3.connect(":memory:")) as db:
        setup(db)
        for order, note in (("A17", "首次审批"), ("A17", "重复审批"), ("D20", "目标变化")):
            try:
                receipt, created = submit(db, "t1", order, note)
                print("回执", receipt, "新增", created)
            except ValueError as exc:
                print("冲突", exc)
        print(db.execute("SELECT * FROM tickets").fetchall())
