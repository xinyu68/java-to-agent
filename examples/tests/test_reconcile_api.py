import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from reconcile import agent, evaluate, java, ledger
from reconcile.app import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "app.sqlite3")) as api:
        yield api


def test_import_and_filter(client):
    content = (Path(__file__).resolve().parents[1] / "reconcile/sample.csv").read_bytes()
    for n in (4, 0):
        reply = client.post("/api/import", files={"file": ("new.csv", content)})
        assert reply.json() == {"inserted": n, "duplicates": 4 - n}
    path = "/api/batch?at=10:20&status=amount"
    assert [r["order_id"] for r in client.get(path).json()] == ["REC-018", "REC-102"]
    assert client.get(path + "&offset=1&limit=1").json()[0]["diff_cents"] == 500
    assert client.get("/api/rows?order_id=REC-099").json() == []
    assert client.get("/api/batch?at=24:00").status_code == 422
    assert (
        client.post("/api/import", files={"file": ("bad.csv", content + b"bad")}).status_code == 422
    )


def test_rules_and_validation(client):
    doc = dict(id="R20-v1", title="联系流程", text="人工查验", start="2026-03-01")
    assert client.post("/api/rules", json=doc).status_code == 200
    assert client.post("/api/rules", json=doc).status_code == 422
    assert client.get("/api/rules?q=R20").json()[0]["id"] == "R20-v1"
    assert not client.get("/api/rules?q=R20&day=2026-02-28&mode=bm25").json()
    assert (
        client.post("/api/investigate", json={"order": "REC-099", "tenant": "demo-b"}).status_code
        == 422
    )
    assert (
        client.post("/api/rules", json=doc, headers={"Origin": "http://elsewhere"}).status_code
        == 403
    )


def test_ndjson_and_persistence(tmp_path):
    db = tmp_path / "app.sqlite3"
    with TestClient(create_app(db)) as api:
        response = api.post("/api/stream", json={"order": "REC-017", "fault": "timeout"})
        events = [json.loads(line) for line in response.iter_lines()]
        assert [e["step"] for e in events[:-1]].count("business_unknown") == 1
        result = events[-1]["result"]
        assert result["status"] == "unknown" and result["facts"]["diff_cents"] is None
        assert len(result["trace_id"]) == 32
    with TestClient(create_app(db)) as api:
        url = "/api/tasks/" + result["task_id"]
        for _ in range(2):
            assert api.post(url + "/resume", json={"note": "待补证"}).json()["state"] == "REVIEWED"
        assert api.post(url + "/resume", json={"note": "冲突"}).status_code == 422
        assert api.get(url + "/export").json()["trace"].count("REVIEWED") == 1
        assert len(api.get("/api/tasks").json()) == 1
        assert api.get("/api/tasks/absent/export").status_code == 404


def test_evaluation_is_isolated(client):
    assert len(evaluate.DEV) == 20 and len(evaluate.HOLDOUT) == 10
    for split, n in (("dev", 20), ("holdout", 10)):
        data = client.post("/api/evaluate?split=" + split).json()
        assert [r["passed"] for r in data] == [n, n, n]
        assert data[2]["avg_tools"] > data[0]["avg_tools"]
    assert not client.get("/api/tasks").json()


def test_judge_rejects_same_status_with_forged_evidence(tmp_path):
    db = tmp_path / "case.sqlite3"
    ledger.seed(db)
    result = agent.investigate(db, "REC-017")
    result["evidence"] = ["FAKE"]
    assert evaluate.judge(evaluate.DEV[0], result, "agent") == "证据"


def test_client_rejects_invalid_scope(tmp_path, monkeypatch):
    import httpx

    db = tmp_path / "api.sqlite3"
    ledger.seed(db)
    version = java.publish(db)
    assert (tmp_path / "reconcile.csv").read_text().count("REC-099") == 0
    read = java.reader("http://test.invalid", version)
    with pytest.raises(PermissionError):
        read("REC-017", "10:05", "demo-b")

    def fake(url, **kwargs):
        return httpx.Response(200, request=httpx.Request("GET", url), text=ledger.DEMO_CSV)

    monkeypatch.setattr(httpx, "get", fake)
    with pytest.raises(TimeoutError):
        read("REC-017", "10:05", "demo-a")
