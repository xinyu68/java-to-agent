import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agent.domain import execute
from hybrid import worker
from hybrid.api import create_app
from hybrid.approval import HybridStore
from hybrid.bridge import ToolRouter, check_delivery_schema, delivery_payload
from mcp_workshop.reader import ReadFailure, read
from multi_case.graph import Batch, build
from multi_case.graph import run as graph_run
from multi_case.team import inspect_order
from production.jobs import LEASE
from production.telemetry import tracer
from verify_hybrid import replay
from verify_hybrid_paths import check_requests, drift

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
    submit_span, = [s for s in spans if s.name == "submit"]
    attempts = {s.attributes["task.attempt"]: s for s in spans if s.name == "investigation"}
    assert set(attempts) == {1, 2}
    assert attempts[1].context.span_id != attempts[2].context.span_id
    assert all(s.parent.span_id == submit_span.context.span_id for s in attempts.values())
    children = [s for s in spans if s.name == "inspect_order"]
    assert len(children) == 2
    for child in children:
        attempt = child.attributes["batch.index"] + 1
        assert child.parent.span_id == attempts[attempt].context.span_id
    assert {c.attributes["result.status"] for c in children} == {"unknown", "delivered"}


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
            cause = {"wrong_order": "wrong_order", "bad_status": "invalid_status"}.get(mode, "upstream_failure")
            with pytest.raises(ReadFailure, match="^" + cause + "$"):
                await read(ToolRouter("alice", http, None), "query_delivery", "A17")
            with pytest.raises(ValueError):
                ToolRouter("bob", http, None, object())

    asyncio.run(run())


def test_batch_wire_contract(lab):
    store, _, api, *_ = lab
    drift(api.get("/openapi.json").json())
    check_requests(api, store)


# region race
@pytest.mark.parametrize(("first", "second", "status"), [
    ("cancel", "reserve", "CANCELLED"), ("reserve", "cancel", "APPROVING"),
])
def test_exclusive(lab, first, second, status):
    store, _, api, *_ = lab
    path = pending(store, api)
    headers = {"cancel": USER, "reserve": INTERNAL}
    assert api.post(path + "/" + first, headers=headers[first]).status_code == 200
    assert api.post(path + "/" + second, headers=headers[second]).status_code == 409
    row = api.get(path, headers=USER).json()
    assert row["status"] == status and not row["receipts"]
# endregion race


def test_mcp_schema_before_decode(monkeypatch):
    tool = SimpleNamespace(name="query_delivery", input_schema={
        "type": "object", "properties": {"order_id": {"type": "integer"}},
        "required": ["order_id"], "additionalProperties": False,
    })
    with pytest.raises(ReadFailure, match="invalid_tool_schema"):
        check_delivery_schema(tool)
    tool.input_schema["properties"]["order_id"]["type"] = "string"
    check_delivery_schema(tool)
    tool.input_schema["required"] = []
    with pytest.raises(ReadFailure, match="invalid_tool_schema"):
        check_delivery_schema(tool)
    monkeypatch.setattr("hybrid.bridge.json.loads", lambda *_: pytest.fail("不能进入解码"))
    with pytest.raises(ReadFailure, match="invalid_tool_reply"):
        delivery_payload(SimpleNamespace(is_error=False, content=[SimpleNamespace(type="image")]))


def test_completed_or_cancelled_are_read_only():
    for status in ("CANCELLED", "SUCCEEDED"):
        def reject_write(request):
            assert request.method == "GET"
            return httpx.Response(200, json={"status": status})

        with httpx.Client(base_url="http://lab", transport=httpx.MockTransport(reject_write)) as api:
            assert replay(api, "/tasks/demo") is None


@pytest.mark.parametrize(("code", "error"), [(200, "wrong_order"), (503, "upstream_failure")])
def test_no_false_delivery(code, error):
    def lookup(req):
        _, kind, order = req.url.path.split("/")
        if kind == "delivery":
            return httpx.Response(code, json={"order_id": "D20", "status": "sent"})
        value = execute("alice", order, "query_" + kind)
        return httpx.Response(200, json={"order_id": order, "status": value})

    async def scenario():
        async with httpx.AsyncClient(base_url="http://java", transport=httpx.MockTransport(lookup)) as client:
            row = await inspect_order(ToolRouter("alice", client, None), "A17", 20, "team")
            assert row["trace"][-1]["error"] == error
            assert row["status"] == "unavailable"
            assert "query_delivery" not in row["facts"]

    asyncio.run(scenario())


def hook_java(monkeypatch, *, fail=False):
    calls = []
    original = worker.routed

    def lookup(req):
        _, kind, order = req.url.path.split("/")
        calls.append((order, kind))
        if fail and kind == "delivery":
            return httpx.Response(503)
        return httpx.Response(200, json={"order_id": order, "status": execute("alice", order, "query_" + kind)})

    @asynccontextmanager
    async def interrupted(owner, java):
        async with original(owner, java) as router, httpx.AsyncClient(
                base_url=java, transport=httpx.MockTransport(lookup)) as client:
            router.http = client
            yield router

    monkeypatch.setattr(worker, "routed", interrupted)
    return calls


# region failure
@pytest.mark.parametrize("crash", [False, True])
def test_transport_and_worker(lab, monkeypatch, crash):
    store, _, api, telemetry, _ = lab
    uid = submit(api, {"orders": ["A17"], "minute": 20})
    calls = hook_java(monkeypatch, fail=not crash)

    def stop(order):
        raise ConnectionError("写入后中断")

    async def steps():
        args = store, "http://java", telemetry
        result = await worker.tick(*args, after_save=stop if crash else None)
        assert result == ("RETRY" if crash else "SUCCEEDED")
        assert await worker.tick(*args) == "IDLE"

    asyncio.run(steps())
    row = store.get("alice", uid)
    assert row["results"][0]["status"] == ("review" if crash else "unavailable")
    assert calls.count(("A17", "delivery")) == 1
# endregion failure


# region fifteenth
def test_fifteen_and_duplicate(lab, monkeypatch):
    store, now, api, telemetry, _ = lab
    body = {"orders": ["A17", "T30", "A17"], "minute": 15}
    uid = submit(api, body)
    calls = hook_java(monkeypatch)

    def stop(order):
        assert order == "A17"
        raise ConnectionError("首笔写入后中断")

    async def steps():
        async with worker.routed("alice", "http://java") as tools:
            rows = await graph_run(build(tools), Batch(**body))
            assert [row["status"] for row in rows] == ["wait", "unknown"]
        calls.clear()
        args = store, "http://java", telemetry
        assert await worker.tick(*args, after_save=stop) == "RETRY"
        assert await worker.tick(*args) == "IDLE"
        now[0] += LEASE
        assert await worker.tick(*args) == "SUCCEEDED"

    asyncio.run(steps())
    row = store.get("alice", uid)
    assert row["attempt"] == 2 and row["receipts"] == []
    assert [r["status"] for r in row["results"]] == ["wait", "unknown"]
    assert [kind for order, kind in calls if order == "A17"] == ["order", "payment", "delivery"]
# endregion fifteenth
