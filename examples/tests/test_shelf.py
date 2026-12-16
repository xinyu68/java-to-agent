import pytest
from fastapi.testclient import TestClient

from shelf.app import create_app

ALICE = {"Authorization": "Bearer demo-a"}
BOB = {"Authorization": "Bearer demo-b"}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite3")) as connection:
        connection.headers.update(ALICE)
        yield connection


def test_roundtrip(client):
    source = "# 图书馆\n接口查询支持分页。"
    uploaded = client.post("/documents/upload", files={"file": ("doc.md", source.encode())})
    assert uploaded.status_code == 201
    record = uploaded.json()
    doc_id = record["id"]
    assert record["title"] == "图书馆"
    assert "owner" not in record
    summary = {"id": doc_id, "title": "图书馆"}
    assert client.get("/documents").json() == [summary]
    path = f"/documents/{doc_id}"
    assert client.get(path).json() == record
    assert client.get(path + "/download").text == source
    assert client.post("/documents/search", json={"query": "分页"}).json() == [summary]
    assert client.post("/documents/search", json={"query": "分页", "title_only": True}).json() == []
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404
    assert client.delete(path).status_code == 404


def test_isolation(client):
    item = client.post("/documents", json={"title": "Bob", "body": "个人材料"}).json()
    path = f"/documents/{item['id']}"
    assert client.get(path, headers=BOB).status_code == 404
    assert client.get(path + "/download", headers=BOB).status_code == 404
    assert client.delete(path, headers=BOB).status_code == 404
    assert client.get("/documents", headers=BOB).json() == []
    assert client.post("/documents/search", headers=BOB, json={"query": "Bob"}).json() == []
    assert client.get(path).status_code == 200
    client.headers.pop("Authorization")
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("name, raw, status", [
    ("a.png", b"img", 415), ("a.md", b"\xff", 422), ("a.md", b" ", 422),
    ("a.txt", b"x" * 65537, 413), ("a.txt", b"x" * 65536, 201),
])
def test_file_validation(client, name, raw, status):
    response = client.post("/documents/upload", files={"file": (name, raw)})
    assert response.status_code == status


@pytest.mark.parametrize("payload", [{}, {"query": " "}, {"query": "q", "limit": 0},
                                     {"query": "q", "owner": "bob"}])
def test_search_constraints(client, payload):
    assert client.post("/documents/search", json=payload).status_code == 422


def test_no_wildcards_or_spoofing(client):
    draft = {"title": "标题", "body": "plain"}
    assert client.post("/documents", json={**draft, "owner": "bob"}).status_code == 422
    created = client.post("/documents", json=draft)
    assert created.status_code == 201
    assert created.headers["X-Request-ID"]
    assert client.post("/documents/search", json={"query": "%"}).json() == []
    assert client.post("/documents/search", json={"query": "_"}).json() == []
    assert client.get("/documents?offset=1").json() == []


def test_reopen(tmp_path):
    path = tmp_path / "persist.sqlite3"
    with TestClient(create_app(path)) as client:
        response = client.post("/documents", headers=ALICE, json={"title": "A", "body": "B"})
        assert response.status_code == 201
    with TestClient(create_app(path)) as client:
        assert client.get("/documents", headers=ALICE).json() == [{"id": 1, "title": "A"}]
