"""两个真实子进程先后访问临时库。时钟和故障均由脚本指定。"""
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def update(db, sql, args):
    with db:
        changed = db.execute(sql, args)
    return changed.rowcount == 1


def claim(db, now, epoch):
    return update(db, "UPDATE task SET epoch=epoch+1, expires=?, status='RUNNING' "
                  "WHERE id=1 AND epoch=? AND deadline>? AND "
                  "(status='QUEUED' OR (status='RUNNING' AND expires<=?))",
                  (now + 5, epoch, now, now))


def renew(db, now, epoch):
    return update(db, "UPDATE task SET expires=? WHERE id=1 AND epoch=? "
                  "AND status='RUNNING' AND expires>? AND deadline>?",
                  (now + 5, epoch, now, now))


def finish(db, now, epoch):
    return update(db, "UPDATE task SET status='SUCCEEDED' WHERE id=1 AND epoch=? "
                  "AND status='RUNNING' AND expires>? AND deadline>?",
                  (epoch, now, now))


def expire(db, now):
    with db:
        return db.execute("UPDATE task SET status='FAILED' WHERE deadline<=? "
                          "AND status IN ('QUEUED','RUNNING')", (now,)).rowcount


def worker(path, name):
    with closing(sqlite3.connect(path)) as db:
        if name == "A":
            print("A claim", claim(db, now=0, epoch=0))
            print("A renew", renew(db, now=3, epoch=1))
            return  # 故意不提交最终报告，进程正常退出
        print("B early", claim(db, now=6, epoch=1))
        print("B claim", claim(db, now=8, epoch=1))
        print("late A", finish(db, now=9, epoch=1))
        print("B finish", finish(db, now=9, epoch=2))


def demo(*, overdue=False):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "tasks.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE task(id INTEGER PRIMARY KEY, status TEXT, "
                       "epoch INTEGER, expires INTEGER, deadline INTEGER)")
            db.execute("INSERT INTO task VALUES (1, 'QUEUED', 0, 0, 12)")
            if overdue:
                db.execute("INSERT INTO task VALUES (2, 'CANCELLED', 0, 0, 12)")
                if not (claim(db, 0, 0) and renew(db, 3, 1) and claim(db, 8, 1)):
                    raise RuntimeError("接管失败")
                print("截止扫描", expire(db, 12), "重复", expire(db, 12))
                print("同秒提交", finish(db, 12, 2))
                print(db.execute("SELECT status, epoch FROM task ORDER BY id").fetchall())
                return
        for name in ("A", "B"):
            subprocess.run([sys.executable, str(Path(__file__).resolve()), str(path), name],
                           check=True, timeout=15)
        with closing(sqlite3.connect(path)) as db:
            print(db.execute("SELECT status, epoch FROM task").fetchone())


if __name__ == "__main__":
    if len(sys.argv) == 1:
        demo()
        demo(overdue=True)
    elif len(sys.argv) == 3 and sys.argv[2] in {"A", "B"}:
        worker(sys.argv[1], sys.argv[2])
    else:
        raise SystemExit("请使用默认运行配置，无需传参")
