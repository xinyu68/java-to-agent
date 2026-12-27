"""第九篇的发布、重试、额度、追踪和退出路径。仅临时数据与受控故障。"""
import asyncio
import sqlite3
from contextlib import closing
from threading import Event

import pytest
from fakeredis import FakeRedis

from main_production import drain
from production.jobs import LEASE, Store
from production.telemetry import tracer
from production.worker import tick
from production_labs import p04_versions as config
from production_labs.p07_outbox import stage
from production_labs.p08_recovery import claim, expire, finish
from production_labs.p11_routing import Attempt, send
from production_labs.p12_budget import reconcile
from production_labs.p13_capacity import estimate
from production_labs.p14_limits import Guard, attempts, compete
from production_labs.p17_metrics import report
from production_labs.p19_llmops import Feedback, labels_for
from verify_production_load import verify as load
from verify_production_tenants import verify as shop
from verify_production_trace import BODY, verify


@pytest.fixture
def storage(tmp_path):
    clock = [3.0]
    store = Store("sqlite:///" + (tmp_path / "queue.db").as_posix(), clock=lambda: clock[0])
    try:
        store.setup()
        yield store, clock
    finally:
        store.engine.dispose()


def test_fixed_artifact(monkeypatch):
    queued = config.submit("blue")
    monkeypatch.setitem(config.PROMPTS, "explain-1", "变更")
    monkeypatch.setitem(config.GRACE, "A1", 99)
    assert config.replay(queued) == ("offline-1", "请人工核对")
    with pytest.raises(ValueError, match="核准版本"):
        config.replay(queued, archive={})


def test_same_name_revoke(storage):
    shop(storage[0])


def test_outbox_replay(tmp_path):
    for action in ("create", "send", "retry", "retry"):
        stage(tmp_path, action)


def test_deadline_wins():
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE task(id, status, epoch, expires, deadline)")
        db.execute("INSERT INTO task VALUES (1, 'RUNNING', 1, 8, 12)")
        db.execute("INSERT INTO task VALUES (2, 'CANCELLED', 0, 0, 12)")
        assert claim(db, 8, 1)
        assert not finish(db, 12, 2)
        assert expire(db, 12) == 1 and expire(db, 12) == 0
        assert not finish(db, 12, 2)
        assert db.execute("SELECT status FROM task ORDER BY id").fetchall() == [
            ("FAILED",), ("CANCELLED",)]


@pytest.mark.parametrize("quota,emitted,ms,valid,calls", [
    (2, False, 900, True, ["primary", "backup"]), (1, False, 900, True, ["primary"]),
    (0, False, 900, True, []), (2, True, 900, True, ["primary"]),
    (2, False, 799, True, ["primary"]), (2, False, 900, False, ["primary"]),
])
def test_dispatch(quota, emitted, ms, valid, calls):
    seen = []

    def unavailable(name):
        seen.append(name)
        return Attempt(503, emitted=emitted)

    send(unavailable, quota=quota, remaining_ms=ms, compatible=valid)
    assert seen == calls


def test_settle_once():
    ledger = reconcile()
    assert (ledger.free, ledger.pending) == (2600, {})
    assert ledger.spent == {"J3/primary": 800, "J3/backup": 1600}
    with pytest.raises(ValueError, match="冲突"):
        ledger.settle("J3/primary", 900)
    assert ledger.free == 2600


def test_capacity_and_actual_queue(storage):
    assert estimate(12, 5, 3, 50, 24) == (8, 240)
    assert load(storage[0]) == {"SUCCEEDED": 6, "FAILED": 1, "CANCELLED": 1, "QUEUED": 2}


def test_half_open():
    assert compete() == ("下游 503", "探测中", 1, "熔断中")
    assert attempts([3, 3, 3]) == 27 and attempts([1, 1, 3]) == 3
    guard = Guard()
    for start in (1, 1.5):
        guard.request(start, lambda: 503)
    with pytest.raises(TimeoutError):
        guard.request(6.5, lambda: (_ for _ in ()).throw(TimeoutError()))
    assert guard.request(7, pytest.fail) == "熔断中"
    assert guard.request(11.5, lambda: 200) == "下游 200"


def test_missing_first():
    rows = [{"ms": 100, "ok": True, "first": None}, {"ms": 300, "ok": False, "first": 40}]
    assert report(rows) == {"requests": 2, "success": 0.5, "p95_ms": 100,
                            "first_samples": 0, "mean_first_ms": None}


def test_cross_process_feedback(tmp_path):
    assert labels_for([Feedback("T30", "trace", "unknown")]) == {}
    assert verify(tmp_path) == (["prompt"], ["T30"], [])


# region graceful
def test_stop_during_first_batch(storage):
    store, now = storage
    first = store.submit("alice", "a", {"orders": ["D20", "T30"], "minute": 5}, "v1", {})
    now[0] += 1
    second = store.submit("alice", "b", BODY, "v1", {})
    stop = Event()
    with FakeRedis(decode_responses=True) as cache:
        asyncio.run(asyncio.wait_for(
            drain(store, cache, tracer(), stop, after_save=lambda order: stop.set()), timeout=20))
    assert store.get("alice", first["id"])["status"] == "SUCCEEDED"
    assert store.get("alice", second["id"])["status"] == "QUEUED"
    assert store.claim()["id"] == second["id"]
# endregion graceful


# region takeover
def test_second_saved(storage):
    store, now = storage
    job = store.submit("alice", "resume", BODY, "v1", {})
    recorded = []

    def crash(order):
        recorded.append(order)
        if order == "T30":
            raise ConnectionError("第二笔已提交")

    with FakeRedis(decode_responses=True) as cache:
        assert asyncio.run(tick(store, cache, after_save=crash)) == "RETRY"
        assert recorded == ["A17", "T30"] and store.claim() is None
        now[0] += LEASE
        resumed = []
        assert asyncio.run(tick(store, cache, after_save=resumed.append)) == "WAITING_APPROVAL"
        assert resumed == ["P40"]
    final = store.decide("alice", job["id"], "approve")
    assert final == store.decide("alice", job["id"], "approve")
    assert final["attempt"] == 2 and final["receipts"] == [job["id"] + "-A17"]
    assert [r["status"] for r in final["results"]] == ["review", "unknown", "presale"]
# endregion takeover
