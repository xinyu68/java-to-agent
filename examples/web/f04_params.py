from typing import Annotated

from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field


class Search(BaseModel):
    query: str
    tags: list[str] = Field(default_factory=list)


app = FastAPI()


@app.post("/libraries/{library_id}/search")
def search(library_id: int, payload: Search,
           limit: Annotated[int, Query(ge=1, le=50)] = 10):
    return {"library": library_id, "limit": limit, **payload.model_dump()}


if __name__ == "__main__":
    with TestClient(app) as client:
        url = "/libraries/3/search"
        result = client.post(url, params={"limit": 2}, json={"query": "接口", "tags": ["后端"]})
        print(result.json())
        assert result.json()["limit"] == 2
        assert client.post(url, json={"query": "接口"}).json()["limit"] == 10
