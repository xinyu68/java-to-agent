"""固定的四条教学记录，时间使用合成的 Unix 秒数。只在新建的临时库中执行一次。"""
from sqlalchemy import insert, text

from hybrid.approval import HybridStore
from production.jobs import jobs

SAMPLE = [
    (4, "bob", 300, "SUCCEEDED"),
    (3, "alice", 200, "SUCCEEDED"),
    (2, "alice", 200, "CANCELLED"),
    (1, "alice", 100, "SUCCEEDED"),
]


def example_store(path):
    store = HybridStore("sqlite:///" + path.as_posix())
    store.setup()
    with store.engine.begin() as db:
        db.execute(text(
            "CREATE INDEX ix_history ON investigation_jobs (owner, created DESC, id DESC)"
        ))
        for n, owner, created, status in SAMPLE:
            uid = f"{n:032x}"
            db.execute(insert(jobs).values(
                id=uid, owner=owner, created=created, status=status,
                key=f"sample-{n}", body={"orders": ["D20" if owner == "alice" else "B01"],
                                         "minute": 20},
                version="history", carrier={"traceparent": f"00-{uid}-0123456789abcdef-01"},
            ))
    return store
