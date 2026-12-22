from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, text

from web.f20_documents import V1, create_app

ALICE = {"X-Reader": "alice"}
BOB = {"X-Reader": "bob"}


# region contract
def test_documents(tmp_path):
    path = tmp_path / "case.db"
    with TestClient(create_app(path)) as client:
        draft = {"title": "A", "body": "B"}
        response = client.post("/documents", headers=ALICE, json=draft)
        assert response.status_code == 201
        url = f"/documents/{response.json()['id']}"
        bad = client.post("/documents", headers=ALICE, json={**draft, "title": " "})
        assert bad.status_code == 422
        spoof = client.post("/documents", headers=ALICE, json={**draft, "owner": "bob"})
        assert spoof.status_code == 422

    with TestClient(create_app(path)) as client:
        detail = client.get(url, headers=ALICE)
        assert detail.status_code == 200
        assert detail.json()["body"] == "B"
        assert "owner" not in detail.json()
        assert client.get(url, headers=BOB).status_code == 404
        assert client.get(url, headers={"X-Reader": "guest"}).status_code == 403
        assert client.get("/documents/999", headers=ALICE).status_code == 404
        assert client.get("/documents/bad", headers=ALICE).status_code == 422
# endregion contract


# region migration
def test_upgrade(tmp_path):
    path = tmp_path / "old.db"
    old = create_engine(URL.create("sqlite", database=str(path)))
    try:
        with old.begin() as db:
            db.execute(text(V1))
            db.execute(text("INSERT INTO notes VALUES (7, 'alice', '旧稿', '旧正文')"))
    finally:
        old.dispose()

    with TestClient(create_app(path)) as client:
        original = client.get("/documents/7", headers=ALICE)
        assert original.status_code == 200
        assert original.json() == {"id": 7, "title": "旧稿", "body": "旧正文", "source": None}
        draft = {"title": "A", "body": "B", "source": "手册"}
        created = client.post("/documents", headers=ALICE, json=draft)
        assert created.status_code == 201
        url = f"/documents/{created.json()['id']}"

    with TestClient(create_app(path)) as client:
        assert client.get(url, headers=ALICE).json()["source"] == "手册"
        assert client.get("/documents/7", headers=ALICE).json() == original.json()
# endregion migration
