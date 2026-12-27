"""本地双库。待发记录和任务同库，另一份 SQLite 模拟可以重复收件的队列。"""
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .p07_queue import save
else:
    from p07_queue import save


# region outbox
def submit(db, task):
    with db:
        db.execute("INSERT INTO jobs VALUES (?)", (task,))
        db.execute("INSERT INTO outbox VALUES (?, 0)", (task,))


def forward(db, queue, stop_after_send):
    rows = db.execute("SELECT task FROM outbox WHERE sent=0 ORDER BY task").fetchall()
    for task, in rows:
        with queue:
            queue.execute("INSERT INTO messages VALUES (?)", (task,))
        if stop_after_send:
            return  # 队列已收下，进程尚未把本地待发记录标记成已发送
        with db:
            db.execute("UPDATE outbox SET sent=1 WHERE task=?", (task,))
# endregion outbox


def stage(root, step):
    with (closing(sqlite3.connect(root / "jobs.db")) as db,
          closing(sqlite3.connect(root / "queue.db")) as queue):
        if step == "create":
            db.executescript("""
                CREATE TABLE jobs(task TEXT PRIMARY KEY);
                CREATE TABLE outbox(task TEXT PRIMARY KEY, sent INTEGER NOT NULL);
                CREATE TABLE reports(task TEXT PRIMARY KEY);
                CREATE TABLE stats(finished INTEGER NOT NULL);
                INSERT INTO stats VALUES (0);
            """)
            queue.execute("CREATE TABLE messages(task TEXT NOT NULL)")
            submit(db, "J3")
        elif step == "send":
            forward(db, queue, stop_after_send=True)
        elif step == "retry":
            forward(db, queue, stop_after_send=False)
        else:
            raise ValueError(step)
        pending = db.execute("SELECT COUNT(*) FROM outbox WHERE sent=0").fetchone()[0]
        messages = queue.execute("SELECT task FROM messages ORDER BY rowid").fetchall()
        print(step, "待发", pending, "队列", len(messages))
        if step == "retry":
            print([save(db, task) for task, in messages])
            count = db.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
            completed = db.execute("SELECT finished FROM stats").fetchone()[0]
            print("报告", count, "完成数", completed)
            assert (pending, len(messages), count, completed) == (0, 2, 1, 1)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        stage(Path(sys.argv[1]), sys.argv[2])
    else:
        with TemporaryDirectory() as root:
            for step in ("create", "send", "retry"):
                subprocess.run([sys.executable, "-B", __file__, root, step], check=True, timeout=20)
