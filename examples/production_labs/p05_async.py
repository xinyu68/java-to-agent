"""使用 FastAPI 验证长任务协议。仅演示一个课堂身份、一个进程。"""
from threading import Lock
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order: str = Field(pattern=r"^[A-Z][0-9]{2}$")
    minute: int = Field(ge=0, le=59)


def build():
    app = FastAPI()
    lock = Lock()
    keys, tasks = {}, {}

    @app.post("/tasks", status_code=202)
    def submit(job: Job, response: Response,
               idempotency_key: Annotated[str, Header(min_length=1, max_length=64)]):
        with lock:
            if idempotency_key in keys:
                previous, task_id = keys[idempotency_key]
                if previous != job:
                    raise HTTPException(409, "同一键对应了不同输入")
            else:
                task_id = f"J{len(tasks) + 1}"
                tasks[task_id] = {"status": "QUEUED"}
                keys[idempotency_key] = (job, task_id)
            response.headers["Location"] = f"/tasks/{task_id}"
            return {"task_id": task_id}

    @app.get("/tasks/{task_id}")
    def lookup(task_id: str):
        with lock:
            if task_id not in tasks:
                raise HTTPException(404, "无可见任务")
            return dict(tasks[task_id])

    def finish(task_id, report):
        with lock:
            tasks[task_id] = {"status": "SUCCEEDED", "report": report}

    return app, finish


if __name__ == "__main__":
    service, complete = build()
    headers = {"Idempotency-Key": "submit-1"}
    with TestClient(service) as client:
        for order in ("A17", "A17", "P40"):
            r = client.post("/tasks", headers=headers, json={"order": order, "minute": 20})
            print(r.status_code, r.headers.get("Location", "-"))
        print(client.get("/tasks/J1").json())
        complete("J1", "review")
        print(client.get("/tasks/J1").json())
