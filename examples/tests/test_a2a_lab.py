import asyncio
import sqlite3
from contextlib import closing

import httpx
import pytest

from a2a_lab.cluster import cluster
from a2a_lab.ledger import Ledger
from a2a_lab.protocol import (
    DONE,
    LOST,
    STOP,
    WAIT,
    Fault,
    cancel,
    card,
    client,
    discover,
    headers,
    payload,
    read,
    send,
)
from a2a_lab.service import decide, relay
from multi_labs.u20_cancel import exercise
from verify_a2a import compare, compete, count_tasks, question


@pytest.fixture(scope="module")
def servers():
    with cluster() as lab, client() as http:
        yield lab, http


def test_handoff(servers):
    lab, http = servers
    assert discover(http, lab.trade, "trade") == lab.trade
    assert discover(http, lab.policy, "policy") == lab.policy
    before = count_tasks(lab)
    first = send(http, lab.trade, lab.alice, "P40")
    assert question(first) == "转交规则专员吗？"
    waiting = compete(lab, first)
    assert question(waiting) == "请补充约定发货日 YYYY-MM-DD"
    assert waiting["id"] == first["id"] and count_tasks(lab) == before + 1
    reply = send(http, lab.trade, lab.alice, "2026-05-31", waiting)
    assert reply["status"]["state"] == DONE
    assert reply["artifacts"][0]["parts"][0]["text"] == "A2 转人工核查"
    assert read(http, lab.trade, lab.alice, first["id"]) == reply
    failed = http.post(lab.trade + "/tasks/" + first["id"] + ":cancel",
                       headers=headers(lab.alice), json={})
    assert failed.status_code == 400
    assert failed.json()["error"]["details"][0]["reason"] == "TASK_NOT_CANCELABLE"
    assert read(http, lab.trade, lab.alice, first["id"]) == reply


def test_same_dates(servers):
    lab, http = servers
    assert compare(http, lab) == (3, 3)


def test_cancel_propagates(servers):
    lab, http = servers
    first = send(http, lab.trade, lab.alice, "P40")
    waiting = send(http, lab.trade, lab.alice, "转交", first)
    with closing(sqlite3.connect(lab.folder / "trade.db")) as db:
        child_id = db.execute("SELECT remote_id FROM jobs WHERE id=?", (waiting["id"],)).fetchone()[0]
    assert child_id != waiting["id"]
    assert read(http, lab.policy, lab.internal, child_id)["status"]["state"] == WAIT
    stop = cancel(http, lab.trade, lab.alice, waiting)
    assert stop["status"]["state"] == STOP
    child = read(http, lab.policy, lab.internal, child_id)
    assert child["status"]["state"] == STOP
    assert "artifacts" not in child and "artifacts" not in stop
    late = http.post(lab.trade + "/message:send", headers=headers(lab.alice),
                     json=payload("2026-05-31", waiting))
    assert late.status_code == 400
    assert read(http, lab.trade, lab.alice, waiting["id"]) == stop


def test_visibility_and_context(servers):
    lab, http = servers
    data = payload("P40")
    url = lab.trade + "/message:send"
    first = http.post(url, headers=headers(lab.alice), json=data).json()["task"]
    assert http.post(url, headers=headers(lab.alice), json=data).json()["task"] == first
    task_url = lab.trade + "/tasks/" + first["id"]
    for denied in (
        http.get(task_url, headers=headers(lab.bob)),
        http.post(task_url + ":cancel", headers=headers(lab.bob), json={}),
        http.post(url, headers=headers(lab.bob), json=payload("转交", first)),
    ):
        assert denied.status_code == 404
        assert denied.json()["error"]["details"][0]["reason"] == "TASK_NOT_FOUND"
    mismatch = payload("转交", {**first, "contextId": "other"})
    assert http.post(url, headers=headers(lab.alice), json=mismatch).status_code == 400
    assert read(http, lab.trade, lab.alice, first["id"]) == first
    assert cancel(http, lab.trade, lab.alice, first)["status"]["state"] == STOP
    assert http.post(lab.policy + "/message:send", headers=headers(lab.alice),
                     json=payload("预售")).status_code == 401


def test_version_and_role(servers):
    lab, http = servers
    url = lab.trade + "/message:send"
    old = headers(lab.alice)
    del old["A2A-Version"]
    response = http.post(url, headers=old, json=payload("P40"))
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["reason"] == "VERSION_NOT_SUPPORTED"
    invalid = payload("P40")
    invalid["message"]["role"] = "ROLE_AGENT"
    assert http.post(url, headers=headers(lab.alice), json=invalid).status_code == 400


def test_stale_copy(tmp_path):
    ledger = Ledger(tmp_path / "tasks.db")
    job = ledger.create("alice", "req", "confirm")
    row = ledger.get("alice", job)
    ledger.move(row, "inflight")
    with pytest.raises(Fault, match="STALE_TURN"):
        ledger.move(row, "inflight")
    assert ledger.get("alice", job)["revision"] == 1


@pytest.mark.parametrize("day", ["明天", "2026-02-29", "20260601"])
def test_invalid_date(day):
    with pytest.raises(Fault, match="INVALID_DATE"):
        decide(day)


def test_peer_card_boundary():
    def changed(request):
        assert not request.headers.get("authorization")
        return httpx.Response(200, json=card("trade", "https://other.invalid"))

    with httpx.Client(transport=httpx.MockTransport(changed)) as http:
        with pytest.raises(ValueError, match="地址"):
            discover(http, "http://127.0.0.1", "trade")


def test_ambiguous_response(tmp_path, monkeypatch):
    import a2a_lab.service as service
    from a2a_lab.ledger import task

    def timeout(*args):
        raise httpx.ReadTimeout("合成故障")

    monkeypatch.setattr(service, "discover", lambda *_: "http://127.0.0.1")
    monkeypatch.setattr(service, "send", timeout)
    db = Ledger(tmp_path / "trade.db")
    row = db.get("alice", db.create("alice", "req", "confirm"))
    result = relay(db, row, "转交", "http://127.0.0.1", "demo")
    assert result["phase"] == "uncertain" and task(result)["status"]["state"] == LOST
    assert "artifacts" not in task(result)


def test_cancel_local():
    assert asyncio.run(exercise()) == (["读取收尾", "订单冲突"], True, False)


def test_task_without_context(servers):
    lab, http = servers
    first = send(http, lab.trade, lab.alice, "P40")
    data = payload("转交", first)
    del data["message"]["contextId"]
    reply = http.post(lab.trade + "/message:send", headers=headers(lab.alice), json=data)
    assert reply.status_code == 200
    task = reply.json()["task"]
    assert (task["id"], task["contextId"]) == (first["id"], first["contextId"])
    assert question(task) == "请补充约定发货日 YYYY-MM-DD"
    assert cancel(http, lab.trade, lab.alice, task)["status"]["state"] == STOP
