"""选修。用真实 Java 入口提交同一任务，核对 Python 追踪、Java 读回及反馈。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx

from hybrid.api import create_app
from hybrid.approval import HybridStore
from hybrid.local import BUSINESS, api_server, java_server
from production.telemetry import tracer
from verify_hybrid import replay
from verify_production_trace import BODY, Journal, database, recover


def verify(root, jar=BUSINESS):
    store = HybridStore(database(root), clock=lambda: 1000)
    try:
        store.setup()
        app = create_app(store, telemetry=tracer(Journal(root / "api.jsonl")))
        with api_server(app) as python, java_server(root, python, jar=jar) as java:
            trace = uuid4().hex
            headers = {"X-Demo-Key": "demo-a", "Idempotency-Key": "trace",
                       "traceparent": f"00-{trace}-0123456789abcdef-01"}
            with httpx.Client(base_url=java, headers=headers, timeout=10, trust_env=False) as client:
                reply = client.post("/tasks", json=BODY)
                job = reply.raise_for_status().json()
                assert reply.status_code == 202 and trace == reply.headers["X-Trace-Id"] == job["trace_id"]
                print("Java → Python", reply.status_code, "追踪一致", flush=True)
                result = recover(root, store, job, java)
                assert result == (["prompt"], ["T30"], [])
                read = client.get("/tasks/" + job["task_id"]).raise_for_status().json()
                assert read["results"][1]["facts"]["query_delivery"] == "timeout"
                print("Java 回查", read["results"][1]["status"], "尝试", read["attempt"])
                final = replay(client, "/tasks/" + job["task_id"])
                assert final["trace_id"] == trace and final["attempt"] == 2
                assert final["task_id"] == job["task_id"]
                print("同一任务与追踪编号，审批后票数", len(final["receipts"]))
    finally:
        store.engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        verify(Path(folder))
