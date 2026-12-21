"""用 SQLite 的条件更新仲裁多个请求。事务内不发网络请求。"""
import sqlite3
from contextlib import closing
from uuid import uuid4

from .protocol import BUSY, DONE, LOST, STOP, WAIT, Fault


class Ledger:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, owner TEXT, context TEXT, phase TEXT, revision INTEGER,
                first_message TEXT, remote_id TEXT, remote_context TEXT, answer TEXT,
                UNIQUE(owner, first_message)
            )""")

    def create(self, owner, first_message, phase):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""INSERT INTO jobs VALUES (?,?,?,?,0,?,NULL,NULL,NULL)
                          ON CONFLICT(owner, first_message) DO NOTHING""",
                       (uuid4().hex, owner, uuid4().hex, phase, first_message))
            return db.execute("SELECT id FROM jobs WHERE owner=? AND first_message=?",
                              (owner, first_message)).fetchone()[0]

    def get(self, owner, ident):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM jobs WHERE id=? AND owner=?", (ident, owner)).fetchone()
            if not row:
                raise Fault("TASK_NOT_FOUND", 404)
            return dict(row)

    # region claim
    def move(self, row, target, child=None, answer=None):
        child = child or {}
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            count = db.execute("""
                UPDATE jobs SET phase=?, revision=revision+1,
                    remote_id=coalesce(?,remote_id), remote_context=coalesce(?,remote_context),
                    answer=?
                WHERE id=? AND owner=? AND phase=? AND revision=?
            """, (target, child.get("id"), child.get("contextId"), answer,
                  row["id"], row["owner"], row["phase"], row["revision"])).rowcount
            if count != 1:
                raise Fault("STALE_TURN")
            return dict(db.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone())
    # endregion claim


def task(row):
    phase = row["phase"]
    state = {"confirm": WAIT, "date": WAIT, "inflight": BUSY,
             "done": DONE, "stopped": STOP, "uncertain": LOST}[phase]
    doc = {"id": row["id"], "contextId": row["context"], "status": {"state": state}}
    if state == WAIT:
        question = "转交规则专员吗？" if phase == "confirm" else "请补充约定发货日 YYYY-MM-DD"
        doc["status"]["message"] = {
            "messageId": f"{row['id']}-{row['revision']}", "taskId": row["id"],
            "contextId": row["context"], "role": "ROLE_AGENT", "parts": [{"text": question}]
        }
    if state == DONE:
        doc["artifacts"] = [{"artifactId": "decision", "parts": [{"text": row["answer"]}]}]
    return doc
