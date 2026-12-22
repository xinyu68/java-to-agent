import sqlite3
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from agent.api import make_app
from agent.bench import compare, grade
from agent.domain import Run, baseline, execute
from agent.flow import build, config, initial, write_once
from agent_native import investigate, model_policy
from try_agent import run, selector

URL = "/agent/tasks"
APPROVE = {"decision": "approve"}


@pytest.fixture
def client(tmp_path):
    with TestClient(make_app(tmp_path / "test.db")) as c:
        yield c


def open_case(client):
    task = client.post(URL, json={"order": "A17", "minute": 20})
    assert task.status_code == 201
    assert task.json()["status"] == "review"
    return URL + "/" + task.json()["id"]


def test_compare():
    rows = list(compare())
    assert len(rows) == 8
    assert all(grade(run, case) for case, runs in rows for run in runs)
    assert [sum(len(runs[i].calls) for _, runs in rows) for i in range(3)] == [26, 22, 22]
    case, runs = rows[0]
    facts = {**runs[0].facts, "search_rules": {"id": "B1"}}
    assert not grade(Run("wait", facts, runs[0].calls), case)
    case, runs = next(row for row in rows if row[0][1] == "T30")
    original = runs[2]
    for incorrect in ("empty", "sent"):
        changed = {**original.facts, "query_delivery": incorrect}
        assert not grade(Run("unknown", changed, original.calls), case)
    assert grade(Run("unknown", original.facts, ["query_order", "query_delivery", "query_payment"]), case)
    assert not grade(Run("unknown", original.facts, ["query_delivery", "query_order", "query_payment"]), case)


@pytest.mark.parametrize("minute,status", [(14, "wait"), (15, "wait"), (16, "review")])
def test_boundary(minute, status):
    assert baseline("alice", "A17", minute, dynamic=True).status == status


def test_access():
    with pytest.raises(PermissionError):
        execute("bob", "A17", "query_payment")
    with pytest.raises(PermissionError):
        execute("alice", "A17", "create_ticket")
    assert baseline("bob", "B01", 20, dynamic=True).status == "no_evidence"


def test_wrong_tool():
    result = run(lambda allowed, facts: "create_ticket")
    assert result["status"] == "blocked"
    assert result["facts"] == {}


def test_choice():
    client = Mock()
    call = SimpleNamespace(type="function_call", name="query_delivery", arguments="{}")
    client.responses.create.return_value = SimpleNamespace(status="completed", output=[call])
    result = run(selector(client, "mock"))
    client.responses.create.assert_called_once()
    assert result["status"] == "wait"
    assert list(result["facts"])[1] == "query_delivery"


def test_timeout(client):
    result = client.post(URL, json={"order": "T30", "minute": 50}).json()
    assert result["status"] == "unknown"
    assert "search_rules" not in result["evidence"]
    assert client.post(URL + "/" + result["id"] + "/resume", json=APPROVE).status_code == 409


def test_invalid(client):
    for obj in ({"minute": 60}, {"order": "bad"}, {"owner": "bob"}, {"minute": "10"}):
        request = {"minute": 20, "order": "A17", **obj}
        assert client.post(URL, json=request).status_code == 422
    assert client.get(URL + "/none", headers={"X-Demo-Key": "?"}).status_code == 401


def test_isolation(client):
    task = open_case(client)
    h = {"X-Demo-Key": "demo-b"}
    for suffix in ("", "/trace", "/events"):
        assert client.get(task + suffix, headers=h).status_code == 404
    assert client.post(task + "/resume", headers=h, json=APPROVE).status_code == 404
    assert client.post(task + "/cancel", headers=h).status_code == 404
    assert client.get(task).json()["status"] == "review"


def test_replay(client):
    task = open_case(client)
    before = client.get(task + "/trace").json()
    assert len(before) == 9
    assert client.post(task + "/resume", json=APPROVE).status_code == 200
    reply = client.get(task + "/events", headers={"Last-Event-ID": "9"})
    assert "text/event-stream" in reply.headers["content-type"]
    assert "event: approval" in reply.text and "event: ticket" in reply.text
    assert "event: decision" not in reply.text
    assert client.get(task + "/events", headers={"Last-Event-ID": "11"}).text == ""


def test_cancel_and_reject(client):
    first, second = open_case(client), open_case(client)
    assert client.post(first + "/cancel").json()["status"] == "cancelled"
    assert client.post(first + "/resume", json=APPROVE).status_code == 409
    assert client.post(second + "/resume", json={"decision": "reject"}).json()["status"] == "rejected"
    assert all(row["kind"] != "ticket" for row in client.get(second + "/trace").json())


def test_concurrent_resume(client):
    task = open_case(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = pool.map(lambda _: client.post(task + "/resume", json=APPROVE).status_code, range(2))
    assert sorted(codes) == [200, 409]
    assert client.get(task).json()["status"] == "ticketed"


# region crash
def test_crash_after_commit(tmp_path):
    path = str(tmp_path / "replay.db")
    cfg = config("t1")

    def fail(db, key):
        write_once(db, key)
        raise RuntimeError("after commit")

    with SqliteSaver.from_conn_string(path) as saver:
        app = build(saver, path, writer=fail)
        app.invoke(initial("t1", "alice", "A17", 20), cfg)
        with pytest.raises(RuntimeError, match="after commit"):
            app.invoke(Command(resume="approve"), cfg)
        assert app.get_state(cfg).next == ("ticket",)
    item = URL + "/t1"
    with TestClient(make_app(path)) as client:
        pending = client.get(item)
        assert pending.status_code == 200 and pending.json()["status"] == "approved"
        assert "待核对" in pending.json()["answer"]
        assert client.post(item + "/resume", json=APPROVE).status_code == 409
        assert client.get(item, headers={"X-Demo-Key": "demo-b"}).status_code == 404
    with SqliteSaver.from_conn_string(path) as saver:
        app = build(saver, path)
        assert app.get_state(cfg).next == ("ticket",)
        assert app.invoke(None, cfg)["status"] == "ticketed"
    with TestClient(make_app(path)) as client:
        result = client.get(item)
        assert result.status_code == 200 and result.json()["status"] == "ticketed"
    db = sqlite3.connect(path)
    assert db.execute("SELECT * FROM tickets").fetchall() == [("t1",)]
    db.close()
# endregion crash


def test_native_observations():
    import json

    client = Mock()
    names = ["query_order", "query_delivery", "query_payment", "search_rules"]
    client.responses.create.side_effect = [
        SimpleNamespace(status="completed", output=[
            SimpleNamespace(type="function_call", name=n, arguments="{}")
        ])
        for n in names
    ]
    status, facts = investigate(model_policy(client, "mock"))
    assert status == "wait" and list(facts) == names
    calls = client.responses.create.call_args_list
    assert len(calls) == 4
    assert json.loads(calls[2].kwargs["input"])["evidence"]["query_delivery"] == "empty"
    assert investigate(lambda names, facts: names[0], "T30", 20)[0] == "unknown"
    assert investigate(lambda names, facts: "query_order")[0] == "blocked"
