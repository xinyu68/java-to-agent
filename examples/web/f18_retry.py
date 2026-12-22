"""在临时数据库里验证重复提交、版本变化与重启恢复。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import BackgroundTasks, FastAPI, Query
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, text


# region schema
def prepare(engine):
    with engine.begin() as db:
        db.execute(text("""
            CREATE TABLE jobs(
                id INTEGER PRIMARY KEY,
                doc_id INTEGER NOT NULL,
                version INTEGER NOT NULL,
                state TEXT NOT NULL,
                UNIQUE(doc_id, version)
            )
        """))
        db.execute(text("CREATE TABLE receipts(id INTEGER PRIMARY KEY)"))


# endregion schema


# region job
def build(engine):
    app = FastAPI()

    def fail(job_id):
        raise RuntimeError(f"上游暂不可用 {job_id}")

    @app.post("/jobs", status_code=202)
    def submit(tasks: BackgroundTasks, doc_id: int = Query(7, ge=1), version: int = Query(1, ge=1)):
        key = {"doc": doc_id, "version": version}
        with engine.begin() as db:
            result = db.execute(text("""
                INSERT INTO jobs(doc_id, version, state) VALUES (:doc, :version, 'pending')
                ON CONFLICT(doc_id, version) DO NOTHING
            """), key)
            created = result.rowcount == 1
            job_id = db.execute(text("""
                SELECT id FROM jobs WHERE doc_id=:doc AND version=:version
            """), key).scalar_one()
        if created:
            tasks.add_task(fail, job_id)
        return {"job_id": job_id}

    return app


# endregion job


# region recover
def recover(engine, *, fail_after_receipt=False):
    with engine.begin() as db:
        ids = list(db.scalars(text("SELECT id FROM jobs WHERE state='pending' ORDER BY id")))
        for job_id in ids:
            db.execute(text("INSERT INTO receipts VALUES (:id)"), {"id": job_id})
            if fail_after_receipt:
                raise RuntimeError("写回执后中断")
            db.execute(text("UPDATE jobs SET state='done' WHERE id=:id"), {"id": job_id})
        return ids


# endregion recover


def verify():
    with TemporaryDirectory() as directory:
        url = URL.create("sqlite", database=str(Path(directory) / "jobs.db"))
        engine = create_engine(url)
        try:
            prepare(engine)
            with TestClient(build(engine), raise_server_exceptions=False) as client:
                for version, expected in [(1, 1), (1, 1), (2, 2)]:
                    r = client.post("/jobs", params={"doc_id": 7, "version": version})
                    print(r.status_code, version, r.json())
                    assert r.status_code == 202 and r.json() == {"job_id": expected}
        finally:
            engine.dispose()
        engine = create_engine(url)
        try:
            first, second = recover(engine), recover(engine)
            print(first, second)
            assert first == [1, 2] and second == []
            with engine.connect() as db:
                receipts = list(db.scalars(text("SELECT id FROM receipts ORDER BY id")))
                assert receipts == [1, 2]
        finally:
            engine.dispose()


if __name__ == "__main__":
    verify()
