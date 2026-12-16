from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

app = FastAPI()


def documents() -> dict[int, str]:
    return {}


@app.get("/documents/{doc_id}")
def read_document(doc_id: int, rows: Annotated[dict, Depends(documents)]):
    if doc_id not in rows:
        raise HTTPException(404, "文档不存在")
    return {"title": rows[doc_id]}


@pytest.fixture
def client():
    app.dependency_overrides[documents] = lambda: {7: "测试手册"}
    try:
        with TestClient(app) as connection:
            yield connection
    finally:
        app.dependency_overrides.pop(documents, None)


@pytest.mark.parametrize("key, status", [("7", 200), ("8", 404), ("bad", 422)])
def test_read(client, key, status):
    response = client.get(f"/documents/{key}")
    assert response.status_code == status
    if status == 200:
        assert response.json() == {"title": "测试手册"}
