import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agent.domain import execute
from hybrid import worker
from hybrid.api import create_app
from hybrid.approval import HybridStore
from hybrid.bridge import ToolRouter
from mcp_workshop.reader import ReadFailure, read
from production.jobs import LEASE
from production.telemetry import tracer

BODY = {"orders": ["T30", "D20"], "minute": 20}
USER = {"X-Demo-Key": "demo-a"}
INTERNAL = {**USER, "X-Lab-Caller": "business"}
PROOF = {"receipts": ["T-1"]}
TRACE = "1234567890abcdef" * 2


@pytest.fixture()
def lab(tmp_path):
    now = [1.0]
    store = HybridStore("sqlite:///" + (tmp_path / "jobs.db").as_posix(), clock=lambda: now[0])
    store.setup()
    exporter = InMemorySpanExporter()
    telemetry = tracer(exporter)
    with TestClient(create_app(store, telemetry=telemetry)) as api:
        yield store, now, api, telemetry, exporter
    store.engine.dispose()


def submit(api, body=BODY):
    h = {**USER, "Idempotency-Key": "one", "traceparent": f"00-{TRACE}-1234567890abcdef-01"}
    response = api.post("/tasks", json=body, headers=h)
    assert response.status_code == 202 and response.json()["trace_id"] == TRACE
    return response.json()["task_id"]


def pending(store, api):
    uid = submit(api, {"orders": ["A17"], "minute": 20})
    assert store.save(store.claim(), status="WAITING_APPROVAL",
                      results=[{"order": "A17", "status": "review"}])
    return "/tasks/" + uid


def test_approval_replay(lab):
    store, _, api, *_ = lab
    path = pending(store, api)
    assert api.post(path + "/reserve", headers=USER).status_code == 403
    assert api.post(path + "/approve", headers=INTERNAL, json=PROOF).status_code == 409
    assert api.post(path + "/reserve", headers=INTERNAL).json()["status"] == "APPROVING"
    assert api.post(path + "/cancel", headers=USER).status_code == 409
    for _ in range(2):
        reply = api.post(path + "/approve", headers=INTERNAL, json=PROOF).json()
        assert reply["status"] == "SUCCEEDED" and reply["receipts"] == ["T-1"]
    other = {"receipts": ["T-2"]}
    assert api.post(path + "/approve", headers=INTERNAL, json=other).status_code == 409


def test_cancel_first_and_isolation(lab):
    store, _, api, *_ = lab
    path = pending(store, api)
    assert api.get(path).status_code == 422
    assert api.get(path + "/events", headers={"X-Demo-Key": "demo-b"}).status_code == 404
    assert api.post(path + "/cancel", headers=USER).json()["status"] == "CANCELLED"
    assert api.post(path + "/reserve", headers=INTERNAL).status_code == 409
    assert "CANCELLED" in api.get(path + "/events", headers=USER).text


def test_early_reservation_cannot_approve_new_results(lab, monkeypatch):
    store, _, api, *_ = lab
    uid = submit(api, {"orders": ["A17", "T30"], "minute": 20})
    job = store.claim()
    first = {"order": "A17", "status": "review"}
    assert store.save(job, results=[first])
    original = store.get

    def racing_get(user, key):
        row = original(user, key)
        if row["status"] == "RUNNING":
            assert store.save(job, status="WAITING_APPROVAL",
                              results=[first, {"order": "T30", "status": "unknown"}])
        return row

    monkeypatch.setattr(store, "get", racing_get)
    assert api.post(f"/tasks/{uid}/reserve", headers=INTERNAL).status_code == 409
    assert original("alice", uid)["status"] == "WAITING_APPROVAL"


def test_resume_and_propagate(lab, monkeypatch):
    store, now, api, telemetry, exporter = lab
    uid = submit(api)
    calls = []

    def lookup(request):
        assert request.headers["Authorization"] == "Bearer demo-a"
        assert request.headers["traceparent"].split("-")[1] == TRACE
        _, kind, order = request.url.path.split("/")
        calls.append((kind, order))
        status = execute("alice", order, "query_" + kind)
        return httpx.Response(200, json={"order_id": order, "status": status})

    @asynccontextmanager
    async def routed(owner, java):
        async with httpx.AsyncClient(base_url=java, transport=httpx.MockTransport(lookup)) as http:
            yield ToolRouter(owner, http, None)

    monkeypatch.setattr(worker, "routed", routed)

    def stop(order):
        raise RuntimeError("simulate restart")

    async def run():
        args = (store, "http://java", telemetry)
        assert await worker.tick(*args, after_save=stop) == "RETRY"
        assert await worker.tick(*args) == "IDLE"
        now[0] += LEASE + 1
        assert await worker.tick(*args) == "SUCCEEDED"

    asyncio.run(run())
    row = store.get("alice", uid)
    assert [r["status"] for r in row["results"]] == ["unknown", "delivered"]
    assert row["attempt"] == 2 and calls.count(("order", "T30")) == 1
    spans = exporter.get_finished_spans()
    assert {s.context.trace_id for s in spans} == {int(TRACE, 16)}
    assert {s.name for s in spans} == {"submit", "investigation", "inspect_order"}


@pytest.mark.parametrize("mode", ["http_error", "timeout", "wrong_order", "bad_status", "bad_json"])
def test_no_invented_empty(mode):
    def lookup(request):
        if mode == "timeout":
            raise httpx.ReadTimeout("test")
        if mode == "bad_json":
            return httpx.Response(200, text="oops")
        data = {"order_id": "D20" if mode == "wrong_order" else "A17",
                "status": "unexpected" if mode == "bad_status" else "empty"}
        return httpx.Response(503 if mode == "http_error" else 200, json=data)

    async def run():
        async with httpx.AsyncClient(base_url="http://java",
                                     transport=httpx.MockTransport(lookup)) as http:
            with pytest.raises(ReadFailure):
                await read(ToolRouter("alice", http, None), "query_delivery", "A17")
            with pytest.raises(ValueError):
                ToolRouter("bob", http, None, object())

    asyncio.run(run())
