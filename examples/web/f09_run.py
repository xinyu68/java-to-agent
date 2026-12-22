from f09_documents.repository import MemoryStore
from f09_documents.routes import build_router
from fastapi import FastAPI
from fastapi.testclient import TestClient


def create_app():
    app = FastAPI()
    app.include_router(build_router(MemoryStore()))
    return app


if __name__ == "__main__":
    with TestClient(create_app(), headers={"X-Reader": "alice"}) as client:
        created = client.post("/documents", json={"title": " A "})
        print(created.status_code, created.json())
        assert created.status_code == 201 and created.json() == {"id": 1, "title": "A"}

        url = f"/documents/{created.json()['id']}"
        found = client.get(url)
        print(found.status_code, found.json())
        assert found.status_code == 200 and found.json() == created.json()

        assert client.get("/documents/8").status_code == 404
        assert client.get("/documents/oops").status_code == 422
        assert client.get(url, headers={"X-Reader": "bob"}).status_code == 404
