from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from coding.history.api import history_app
from coding.history.fixtures import example_store
from production.jobs import jobs
from verify_history import ALICE, BOB, verify
from verify_history_paths import verify as verify_paths


def test_actual_query_paths(tmp_path):
    verify_paths(tmp_path)


@pytest.fixture()
def lab(tmp_path: Path):
    store = example_store(tmp_path / "history.sqlite3")
    with TestClient(history_app(store)) as api:
        yield api, store
    store.engine.dispose()


def test_page_contract(lab):
    api, _ = lab
    verify(api)


def test_same_time_order_and_last_full_page(lab):
    api, _ = lab
    cursor = None
    for n in (3, 2, 1):
        params = {"limit": "1"}
        if cursor is not None:
            params["cursor"] = cursor
        page = api.get("/tasks", headers=ALICE, params=params).raise_for_status().json()
        assert [row["task_id"] for row in page["items"]] == [f"{n:032x}"]
        cursor = page["next_cursor"]
        assert cursor == (f"{n:032x}" if n != 1 else None)


def test_insert_between_pages(lab):
    api, _ = lab
    first = api.get("/tasks", headers=ALICE).json()
    created = api.post("/tasks", headers={**ALICE, "Idempotency-Key": "new"},
                       json={"orders": ["A17"], "minute": 20})
    assert created.status_code == 202
    last = api.get("/tasks", headers=ALICE, params={"cursor": first["next_cursor"]}).json()
    assert [r["task_id"] for r in last["items"]] == [f"{1:032x}"]
    refreshed = api.get("/tasks", headers=ALICE).json()
    assert refreshed["items"][0]["task_id"] == created.json()["task_id"]
    assert api.get("/tasks", headers=BOB).json()["items"][0]["task_id"] == f"{4:032x}"


def test_other_owner_insert_between_pages(lab):
    api, _ = lab
    first = api.get("/tasks", headers=ALICE).json()
    new = api.post("/tasks", headers={**BOB, "Idempotency-Key": "new-b"},
                   json={"orders": ["B01"], "minute": 20})
    assert new.status_code == 202
    last = api.get("/tasks", headers=ALICE, params={"cursor": first["next_cursor"]}).json()
    assert [row["task_id"] for row in last["items"]] == [f"{1:032x}"]
    assert api.get("/tasks", headers=ALICE).json() == first
    assert api.get("/tasks", headers=BOB).json()["items"][0]["task_id"] == new.json()["task_id"]


def test_unknown_and_invisible_cursor_are_indistinguishable(lab):
    api, store = lab
    token = f"{4:032x}"
    before = api.get("/tasks", headers=ALICE, params={"cursor": token})
    with store.engine.begin() as db:
        db.execute(delete(jobs).where(jobs.c.id == token))
    after = api.get("/tasks", headers=ALICE, params={"cursor": token})
    assert before.status_code == after.status_code == 422 and before.json() == after.json()
    assert api.get("/tasks", headers=BOB).json() == {"items": [], "next_cursor": None}


def test_invalid_parameters(lab):
    api, _ = lab
    for limit in ("", "0", "03", "2.0", "-1", "51"):
        assert api.get("/tasks", headers=ALICE, params={"limit": limit}).status_code == 422
    for cursor in ("", "03", "f" * 31, "g" * 32):
        assert api.get("/tasks", headers=ALICE, params={"cursor": cursor}).status_code == 422
    assert api.get("/tasks?limit=50", headers=ALICE).status_code == 200
    headers = [("X-Demo-Key", "demo-a"), ("X-Demo-Key", "demo-b")]
    assert api.get("/tasks", headers=headers).status_code == 401
