"""每个用例只观察一个输入变化。所有身份、文档和存储均用于本地练习。"""

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from extension import identity
from extension import service as shared
from shelf.app import create_app as create_shelf
from verify_extension import headers
from web import (
    f04_contract,
    f04_params,
    f07_errors,
    f08_depends,
    f08_lease,
    f08_scope,
    f18_ownership,
)
from web.f09_documents import service
from web.f09_documents.repository import MemoryStore
from web.f09_documents.routes import build_router


def test_search_upgrade():
    route = "/libraries/3/search"
    with TestClient(f04_params.app, headers={"X-Reader": "alice"}) as old:
        original = old.post(route, params={"limit": 30}, json={"query": "接口"})
        assert original.status_code == 200
        assert original.json() == {"library": 3, "limit": 30, "query": "接口", "tags": []}
    f04_contract.check_upgrade()
    with TestClient(f04_contract.app) as new:
        missing = new.post(route, json={"query": "接口", "where": {}})
        assert missing.status_code == 422
        assert missing.json()["detail"][0]["loc"] == ["header", "x-reader"]


def test_document_errors():
    with TestClient(f07_errors.app) as api:
        ok = api.get("/documents/7")
        absent = api.get("/documents/8")
        invalid = api.get("/documents/oops")
        wrong = api.post("/documents/7")
        no_route = api.get("/other")
    assert ok.status_code == 200
    assert absent.status_code == 404
    assert absent.json()["code"] == "DOC_MISSING" and absent.json()["document_id"] == 8
    assert invalid.status_code == 422
    assert invalid.json()["fields"] == [{"loc": ["path", "document_id"], "type": "int_parsing"}]
    assert wrong.status_code == 405 and "GET" in wrong.headers["Allow"]
    assert no_route.status_code == 404 and no_route.json()["code"] == "HTTP_ERROR"
    assert len({res.headers["X-Request-ID"] for res in (ok, absent, invalid, wrong, no_route)}) == 5
    for response in (invalid, wrong, no_route):
        assert "document_id" not in response.json()
    for response in (absent, invalid, wrong, no_route):
        assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_dependency_cache_and_cleanup():
    f08_depends.verify()
    assert f08_depends.calls.count("alice") == 2
    marks = ["borrow", "read", "release", "returned"]
    assert f08_lease.observe(7) == (200, marks)
    assert f08_lease.observe(8) == (404, marks)
    for scope, first in [("function", 0), ("request", 1)]:
        events = f08_scope.run(scope)
        assert f"first:{first}" in events and events[-1] == "return:0"


def test_memory_service_without_http():
    store = MemoryStore()
    with pytest.raises(service.EmptyTitle):
        service.create(store, "alice", " ")
    saved = service.create(store, "alice", " A ")
    assert saved.id == 1 and saved.title == "A"
    assert service.find(store, "alice", saved.id) == saved
    with pytest.raises(service.MissingDocument):
        service.find(store, "bob", saved.id)


def test_router_end_to_end():
    app = FastAPI()
    app.include_router(build_router(MemoryStore()))
    with TestClient(app, headers={"X-Reader": "alice"}) as api:
        response = api.post("/documents", json={"title": "A"})
        assert response.status_code == 201 and response.json() == {"title": "A", "id": 1}
        url = f"/documents/{response.json()['id']}"
        assert api.get(url).json() == response.json()
        assert api.get("/documents/999").status_code == 404
        assert api.get("/documents/bad").status_code == 422
        assert api.get(url, headers={"X-Reader": "bob"}).status_code == 404
        assert api.post("/documents", json={"title": " "}).status_code == 422
        assert api.post("/documents", json={"title": "B", "owner": "bob"}).status_code == 422
        assert api.post("/documents", json={"title": "B"}).json()["id"] == 2
        api.headers.pop("X-Reader")
        assert api.get(url).status_code == 422


# region text_file
def test_text_file(tmp_path):
    raw = "# A\r\nB".encode("utf-8-sig")
    alice = {"Authorization": "Bearer demo-a"}
    with TestClient(create_shelf(tmp_path / "files.db"), headers=alice) as api:
        result = api.post("/documents/upload", files={"file": ("note.md", raw)})
        assert result.status_code == 201
        record = result.json()
        assert record["title"] == "A" and record["body"] == "# A\r\nB"

        url = f"/documents/{record['id']}/download"
        download = api.get(url)
        assert download.status_code == 200
        assert download.content == b"# A\r\nB"
        assert download.content != raw
# endregion text_file


def test_byte_limit_includes_bom(tmp_path):
    raw = "# A\r\nB".encode("utf-8-sig")
    exact = raw + b"z" * (65536 - len(raw))
    with TestClient(create_shelf(tmp_path / "limit.db")) as client:
        client.headers["Authorization"] = "Bearer demo-a"
        for data, expected in [(exact, 201), (exact + b"x", 413)]:
            result = client.post("/documents/upload", files={"file": ("a.md", data)})
            assert result.status_code == expected
        assert len(client.get("/documents").json()) == 1


def test_personal_ownership():
    f18_ownership.verify()
    with TestClient(f18_ownership.create_app()) as api:
        api.headers["Authorization"] = "Bearer a-write"
        url = "/documents/7"
        for data in [{"title": " "}, {"title": "篡改", "owner": "bob"}]:
            assert api.patch(url, json=data).status_code == 422
            assert api.get(url).json()["title"] == "旧标题"
        assert api.patch("/documents/8", json={"title": "B"}).status_code == 404


# region role
def test_role_change_with_warm_cache(tmp_path, monkeypatch):
    with TestClient(shared.create_app(tmp_path / "roles.db")) as api:
        writer = headers(api, "blue-editor", "read write")
        green = headers(api, "green-reader")
        added = api.post("/documents", headers=writer, json={"titles": ["A"]})
        assert added.status_code == 201
        url = f"/documents/{added.json()['ids'][0]}"
        assert api.get(url, headers=writer).headers["X-Lab-Cache"] == "miss"

        monkeypatch.setitem(identity.permissions, "editor", {"read"})
        denied = api.post("/documents", headers=writer, json={"titles": ["B"]})
        assert denied.status_code == 403
        known = api.get(url, headers=writer)
        assert known.status_code == 200 and known.headers["X-Lab-Cache"] == "hit"
        assert known.json()["title"] == "A"
        assert api.get(url, headers=green).status_code == 404
# endregion role


# region lookup
def test_tenant_lookup_count(tmp_path, monkeypatch):
    lookup = AsyncMock(wraps=shared.find_document)
    monkeypatch.setattr(shared, "find_document", lookup)
    with TestClient(shared.create_app(tmp_path / "lookups.db")) as api:
        writer = headers(api, "blue-editor")
        reader = headers(api, "blue-reader")
        other = headers(api, "green-reader")
        created = api.post("/documents", headers=writer, json={"titles": ["A"]})
        doc_id = created.json()["ids"][0]
        url = f"/documents/{doc_id}"
        assert api.get(url, headers=reader).status_code == 200
        assert api.get(url, headers=reader).status_code == 200
        assert api.get(url, headers=other).status_code == 404
        assert [call.args[1:] for call in lookup.await_args_list] == [
            ("blue", doc_id),
            ("green", doc_id),
        ]
# endregion lookup
