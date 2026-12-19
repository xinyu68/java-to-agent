"""模拟失败后重启，只在临时数据库里写一条任务。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, text


# region job
def build(engine):
    app = FastAPI()

    def fail(job_id):
        raise RuntimeError(f"上游暂不可用 {job_id}")

    @app.post("/jobs", status_code=202)
    def submit(tasks: BackgroundTasks):
        with engine.begin() as db:
            result = db.execute(text("INSERT INTO jobs (state) VALUES ('pending')"))
            job_id = result.lastrowid
        tasks.add_task(fail, job_id)
        return {"job_id": job_id}

    return app


def recover(engine):
    with engine.begin() as db:
        ids = list(db.scalars(text("SELECT id FROM jobs WHERE state='pending'")))
        for job_id in ids:
            db.execute(text("INSERT INTO receipts VALUES (:id)"), {"id": job_id})
            db.execute(text("UPDATE jobs SET state='done' WHERE id=:id"), {"id": job_id})
        return ids


# endregion job


def verify():
    with TemporaryDirectory() as directory:
        url = URL.create("sqlite", database=str(Path(directory) / "jobs.db"))
        engine = create_engine(url)
        try:
            with engine.begin() as db:
                db.execute(text("CREATE TABLE jobs(id INTEGER PRIMARY KEY,state TEXT)"))
                db.execute(text("CREATE TABLE receipts(id INTEGER PRIMARY KEY)"))
            with TestClient(build(engine), raise_server_exceptions=False) as client:
                r = client.post("/jobs")
                print(r.status_code, r.json())
                assert r.status_code == 202 and r.json() == {"job_id": 1}
        finally:
            engine.dispose()
        engine = create_engine(url)
        try:
            first, second = recover(engine), recover(engine)
            print(first, second)
            assert first == [1] and second == []
            with engine.connect() as db:
                assert db.scalar(text("SELECT count(*) FROM receipts")) == 1
        finally:
            engine.dispose()


if __name__ == "__main__":
    verify()
