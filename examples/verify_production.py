"""右键运行。真实 FastAPI、数据库和 MCP，受控的时钟、模型和 Redis 替身。"""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from fakeredis import FakeRedis
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from production.api import create_app
from production.jobs import LEASE, Store
from production.telemetry import tracer
from production.worker import tick


def verify(url):
    now = [1000.0]
    store = Store(url, clock=lambda: now[0])
    cache = FakeRedis(decode_responses=True)
    exporter = InMemorySpanExporter()
    telemetry = tracer(exporter)
    completed = []

    def interrupt(order):
        completed.append(order)
        raise ConnectionError("在第一个订单落库之后注入故障")

    try:
        store.setup()
        with TestClient(create_app(store, telemetry=telemetry)) as client:
            body = {"orders": ["A17", "T30", "P40", "A17"], "minute": 20}
            key = {"Idempotency-Key": "case-01"}
            response = client.post("/tasks", json=body, headers=key)
            assert response.status_code == 202
            job = response.json()
            path = "/tasks/" + job["task_id"]
            assert client.post("/tasks", json=body, headers=key).json() == job
            assert client.post("/tasks", json={**body, "minute": 10}, headers=key).status_code == 409
            assert client.get(path, headers={"x-demo-key": "demo-b"}).status_code == 404
            print("提交", job["status"], "同键复用，换参数 409，跨用户 404")
            assert asyncio.run(tick(store, cache, telemetry, after_save=interrupt)) == "RETRY"
            partial = client.get(path).json()
            assert [r["order"] for r in partial["results"]] == ["A17"]
            assert store.claim() is None
            now[0] += LEASE + 1
            outcome = asyncio.run(tick(store, cache, telemetry, after_save=completed.append))
            assert outcome == "WAITING_APPROVAL"
            assert completed == ["A17", "T30", "P40"]
            rows = client.get(path).json()["results"]
            states = [row["status"] for row in rows]
            assert states == ["review", "unknown", "presale"]
            print("完成顺序", completed, states)
            approved = client.post(path + "/approve").json()
            assert approved == client.post(path + "/approve").json()
            assert len(approved["receipts"]) == 1 and approved["receipts"][0].endswith("-A17")
            assert approved["status"] == "SUCCEEDED" and approved["attempt"] == 2
            spans = exporter.get_finished_spans()
            related = [s for s in spans if format(s.context.trace_id, "032x") == job["trace_id"]]
            assert sum(s.name == "investigation" for s in related) == 2
            assert sum(s.name == "inspect_order" for s in related) == 3
            assert any(e.name == "provider.limited" for s in related for e in s.events)
            print("接管 1 次，重复审批后回执 1 份，追踪到 3 笔调查")
    finally:
        cache.close()
        store.engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify("sqlite:///" + (Path(directory) / "jobs.db").as_posix())
