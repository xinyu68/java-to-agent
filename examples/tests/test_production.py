"""第九篇。所有写入都使用测试专属库。"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml
from fakeredis import FakeRedis
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from production.api import create_app
from production.gateway import Gateway, Limited
from production.jobs import LEASE, MAX_ATTEMPTS, Conflict, Store
from production.telemetry import tracer
from production.worker import tick
from production_labs.p17_metrics import report
from production_labs.p19_llmops import Version, compare
from production_labs.p20_evaluation import EXPECTED, gate, gate_rows
from production_labs.p21_compose import check
from production_labs.p23_rollout import experiment
from verify_production import verify

BODY = {"orders": ["A17", "T30", "P40"], "minute": 20}


@pytest.fixture()
def queue(tmp_path):
    now = [10.0]
    store = Store("sqlite:///" + (tmp_path / "test.db").as_posix(), clock=lambda: now[0])
    store.setup()
    yield store, now
    store.engine.dispose()


def add(store, key="id1", version="v1"):
    return store.submit("alice", key, BODY, version, {})


def test_recovery_and_trace(tmp_path):
    verify("sqlite:///" + (tmp_path / "resume.db").as_posix())


def test_submit_race_and_replay(queue):
    store, _ = queue
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(lambda _: add(store)["id"], range(12)))
        assert len(set(ids)) == 1
        winners = list(pool.map(lambda _: store.claim(), range(4)))
        assert sum(x is not None for x in winners) == 1
    assert add(store, version="v2")["version"] == "v1"


def test_stale_worker(queue):
    store, now = queue
    uid = add(store)["id"]
    first = store.claim()
    now[0] += LEASE - 1
    assert store.save(first)
    now[0] += 2
    assert store.claim() is None
    now[0] += LEASE
    assert not store.save(first)
    next_job = store.claim()
    assert next_job["attempt"] == 2
    assert not store.save(first, status="SUCCEEDED")
    assert store.get("alice", uid)["status"] == "RUNNING"


def test_poison_task(queue):
    store, now = queue
    uid = add(store)["id"]
    for i in range(MAX_ATTEMPTS):
        assert store.claim()["attempt"] == i + 1
        now[0] += LEASE
    assert store.claim() is None
    assert store.get("alice", uid)["status"] == "FAILED"


def test_cancel_during_task(queue):
    store, _ = queue
    job = add(store)
    visits = []

    def stop(order):
        visits.append(order)
        store.decide("alice", job["id"], "cancel")

    with FakeRedis(decode_responses=True) as cache:
        assert asyncio.run(tick(store, cache, after_save=stop)) == "LOST"
    assert visits == ["A17"]
    assert store.get("alice", job["id"])["status"] == "CANCELLED"
    assert store.claim() is None


def test_api_isolation(queue):
    store, _ = queue
    with TestClient(create_app(store)) as client:
        assert client.get("/health/ready").status_code == 200
        assert client.post("/tasks", json=BODY).status_code == 422
        headers = {"Idempotency-Key": "k1"}
        path = "/tasks/" + client.post("/tasks", json=BODY, headers=headers).json()["task_id"]
        assert client.post("/tasks", json={**BODY, "owner": "bob"}, headers=headers).status_code == 422
        assert client.post(path + "/cancel", headers={"x-demo-key": "demo-b"}).status_code == 404
        assert client.post(path + "/approve").status_code == 409
        assert client.post(path + "/cancel").json()["status"] == "CANCELLED"
        assert client.post(path + "/cancel").json()["status"] == "CANCELLED"
        assert client.post(path + "/approve").status_code == 409


def test_gateway_scope_and_budget():
    sink = InMemorySpanExporter()
    info = {"owner": "alice", "version": "v1"}
    ask = ("reviewer", ("accept", "hold"), {"kind": "普通"})
    with FakeRedis(decode_responses=True) as cache, tracer(sink).start_as_current_span("call") as span:
        assert Gateway(cache, info, span).choose(*ask) == "accept"
        assert Gateway(cache, info, span, limit=0).choose(*ask) == "accept"
        for other in [{**info, "owner": "bob"}, {**info, "version": "v2"}]:
            with pytest.raises(Limited):
                Gateway(cache, other, span, limit=0).choose(*ask)
    events = [e.name for e in sink.get_finished_spans()[0].events]
    assert events == ["provider.limited", "provider.accepted", "cache.hit"]


def test_quota_in_task_group(queue, monkeypatch):
    store, _ = queue
    job = add(store)
    def deny(*args):
        raise Limited("quota")

    monkeypatch.setattr(Gateway, "choose", deny)
    with FakeRedis(decode_responses=True) as cache:
        assert asyncio.run(tick(store, cache)) == "FAILED"
    assert store.get("alice", job["id"])["status"] == "FAILED"


def test_metrics():
    assert report([])["p95_ms"] is None
    samples = [{"ms": i, "ok": True, "first": None} for i in range(1, 21)]
    assert report(samples)["p95_ms"] == 19


def test_version_experiment():
    a = Version("model", "p1", "v1", "t1")
    b = Version("model", "p2", "v1", "t1")
    _, lost, gained = compare(a, b, EXPECTED, EXPECTED, {**EXPECTED, "T30": "review"})
    assert lost == ["T30"] and not gained
    with pytest.raises(ValueError):
        compare(a, a, EXPECTED, EXPECTED, EXPECTED)


def test_release_gate(queue):
    store, _ = queue
    data = {**BODY, "orders": [*BODY["orders"], "B01"]}
    with FakeRedis(decode_responses=True) as cache, TestClient(create_app(store)) as client:
        job = client.post("/tasks", headers={"Idempotency-Key": "gate"}, json=data).json()
        assert asyncio.run(tick(store, cache)) == "WAITING_APPROVAL"
        rows = client.get("/tasks/" + job["task_id"]).json()["results"]
    assert gate_rows(rows) == (True, "全部通过")
    bad = [{"order": "T30", "status": "review"}, *rows]
    assert gate_rows(bad) == (False, "重复订单")
    assert gate_rows(rows[:-1]) == (False, "评测样本不完整")
    answers = {r["order"]: r["status"] for r in rows}
    assert gate(answers)[0]
    assert not gate({**answers, "T30": "review"})[0]
    assert not gate({"T30": "unknown"})[0]
    assert experiment(50) == (95, "v2", "v1")


def test_compose_file():
    root = Path(__file__).resolve().parents[1]
    config = yaml.safe_load((root / "compose.yaml").read_text(encoding="utf-8"))
    assert check(config) == ["api", "cache", "db", "worker"]
    assert (root / config["services"]["api"]["build"]["dockerfile"]).is_file()


def test_early_approval_cannot_consume_later_results(queue, monkeypatch):
    store, _ = queue
    uid = add(store)["id"]
    job = store.claim()
    original = store.get

    def stale(owner, task):
        snapshot = original(owner, task)
        monkeypatch.setattr(store, "get", original)
        assert store.save(job, results=[{"order": "A17", "status": "review"}],
                          status="WAITING_APPROVAL")
        return snapshot

    monkeypatch.setattr(store, "get", stale)
    with pytest.raises(Conflict):
        store.decide("alice", uid, "approve")
    assert store.get("alice", uid)["status"] == "WAITING_APPROVAL"
    assert store.decide("alice", uid, "approve")["receipts"] == [uid + "-A17"]
