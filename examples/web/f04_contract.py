"""请求绑定、嵌套模型、输出过滤与 OpenAPI 契约。"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, FastAPI, File, Form, Header, Path, Query, UploadFile
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field


# region core
# region inputs
class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tags: list[Annotated[str, Field(min_length=1)]] = Field(default_factory=list)


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1)
    where: Filter
# endregion inputs


@dataclass(frozen=True)
class Note:
    title: str
    tags: tuple[str, ...]
    owner: str
    note: str


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    title: str


def load(owner, library):
    return (
        [Note("接口规范", ("接口", "后端"), "alice", "未公开批注")]
        if (owner, library) == ("alice", 3)
        else []
    )


def select_notes(notes, criteria):
    return [
        doc
        for doc in notes
        if criteria.query in doc.title and set(criteria.where.tags).issubset(doc.tags)
    ]


# endregion core


# region binding
router = APIRouter(prefix="/libraries")


@router.post("/{library}/search", response_model=list[View])
def search(
    library: Annotated[int, Path(gt=0)],
    criteria: Search,
    x_reader: Annotated[str, Header()],
    limit: Annotated[int, Query(gt=0, le=20)] = 10,
):
    notes = load(x_reader, library)
    return select_notes(notes, criteria)[:limit]


@router.post("/preview")
async def preview(title: Annotated[str, Form()], file: Annotated[UploadFile, File()]):
    return {"title": title, "prefix": (await file.read(4)).hex()}


app = FastAPI()
app.include_router(router)
# endregion binding


# region verify
def verify():
    url = "/libraries/3/search"
    data = {"query": "接口", "where": {"tags": ["后端"]}}
    with TestClient(app, headers={"X-Reader": "alice"}) as client:
        response = client.post(url, params={"limit": 1}, json=data)
        assert response.json() == [{"title": "接口规范"}]
        assert client.post(url, json=data, headers={"X-Reader": "bob"}).json() == []
        print(response.json())
        bad = client.post(
            url, params={"limit": 0}, json={"query": "接口", "where": {"tags": ["后端", ""]}}
        )
        assert bad.status_code == 422
        locations = sorted(e["loc"] for e in bad.json()["detail"])
        assert locations == [["body", "where", "tags", 1], ["query", "limit"]]
        print(locations)
        r = client.post(
            "/libraries/preview", data={"title": "草稿"}, files={"file": ("a.txt", b"API!")}
        )
        assert r.json() == {"title": "草稿", "prefix": "41504921"}
        print(r.json())
        operation = client.get("/openapi.json").json()["paths"]["/libraries/{library}/search"][
            "post"
        ]
        assert {p["in"] for p in operation["parameters"]} == {"path", "header", "query"}
        assert "application/json" in operation["requestBody"]["content"]
        schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
        assert schema["items"]["$ref"].endswith("/View")


# endregion verify


# region migration
def check_upgrade():
    url = "/libraries/3/search"
    with TestClient(app, headers={"X-Reader": "alice"}) as client:
        body = {"query": "接口"}
        failed = client.post(url, params={"limit": 30}, json=body)
        assert failed.status_code == 422
        paths = sorted(item["loc"] for item in failed.json()["detail"])
        assert paths == [["body", "where"], ["query", "limit"]]
        print(failed.status_code, paths)

        fixed = client.post(url, params={"limit": 20}, json={**body, "where": {}})
        assert fixed.status_code == 200 and fixed.json() == [{"title": "接口规范"}]
        print(fixed.status_code, fixed.json())
# endregion migration


if __name__ == "__main__":
    verify()
    check_upgrade()
