"""用内存队列模拟重复投递，用 SQLite 验证同一业务键只写一次。"""
import sqlite3
from collections import deque
from contextlib import closing


def save(db, task):
    with db:
        row = db.execute(
            "INSERT INTO reports(task) VALUES (?) ON CONFLICT(task) DO NOTHING",
            (task,),
        )
        if row.rowcount:
            db.execute("UPDATE stats SET finished=finished+1")
    return "inserted" if row.rowcount else "duplicate"


def consume(db):
    pending = deque([("J1", 1), ("J2", 1)])
    dead = []
    while pending:
        task, attempt = pending.popleft()
        if task == "J2":  # 模拟下游持续不可用
            if attempt < 2:
                pending.append((task, attempt + 1))
                print(task, attempt, "retry")
            else:
                dead.append(task)
                print(task, attempt, "dead")
            continue
        result = save(db, task)
        if attempt == 1:  # 事务已提交，消费者还没来得及确认
            pending.append((task, attempt + 1))
            print(task, attempt, result, "ack_lost")
        else:
            print(task, attempt, result, "ack")
    return dead


if __name__ == "__main__":
    with closing(sqlite3.connect(":memory:")) as conn:
        with conn:
            conn.execute("CREATE TABLE reports(task TEXT PRIMARY KEY)")
            conn.execute("CREATE TABLE stats(finished INTEGER NOT NULL)")
            conn.execute("INSERT INTO stats VALUES (0)")
        failed = consume(conn)
        print("完成数", conn.execute("SELECT finished FROM stats").fetchone()[0])
        print("失败队列", failed)
