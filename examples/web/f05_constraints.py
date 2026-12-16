from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field


class Search(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=1, max_length=100)
    limit: int = Field(default=10, ge=1, le=50, strict=True)


app = FastAPI()


@app.post("/search")
def search(payload: Search):
    return payload


with TestClient(app) as client:
    for data in ({}, {"query": " "}, {"query": "a", "limit": "5"}, {"query": "a", "limit": 5}):
        response = client.post("/search", json=data)
        if response.status_code == 422:
            issue = response.json()["detail"][0]
            print(issue["loc"], issue["type"])
        else:
            print(response.status_code, response.json())
