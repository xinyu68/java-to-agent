from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel


class DocumentView(BaseModel):
    id: int
    title: str


app = FastAPI()


@app.get("/documents/7", response_model=DocumentView)
def document():
    return {"id": 7, "title": "规范", "internal_note": "待复核"}


with TestClient(app) as client:
    payload = client.get("/documents/7").json()
    print(payload)
    assert payload == {"id": 7, "title": "规范"}
