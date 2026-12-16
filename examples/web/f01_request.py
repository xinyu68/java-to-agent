from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


@app.get("/documents/{doc_id}")
def read_document(doc_id: int):
    return {"id": doc_id}


with TestClient(app) as client:
    result = client.get("/documents/7")
    print(result.status_code, result.json())
    assert result.json() == {"id": 7}
    assert client.get("/documents/oops").status_code == 422
