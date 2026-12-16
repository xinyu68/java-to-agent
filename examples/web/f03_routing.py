from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


@app.get("/documents/recent")
def recent():
    return {"items": [7, 9]}


@app.get("/documents/{doc_id}")
def document(doc_id: int):
    return {"id": doc_id}


with TestClient(app) as client:
    assert client.get("/documents/recent").json()["items"] == [7, 9]
    assert client.get("/documents/7").json()["id"] == 7
    print(client.post("/documents/7").status_code)
