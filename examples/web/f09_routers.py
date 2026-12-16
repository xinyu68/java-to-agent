from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient


def filter_titles(rows: list[str], word: str) -> list[str]:
    return [row for row in rows if word.casefold() in row.casefold()]


router = APIRouter(prefix="/documents", tags=["文档"])


@router.get("/search")
def search(q: str):
    return filter_titles(["API 指南", "日志"], q)


app = FastAPI()
app.include_router(router, prefix="/v1")

with TestClient(app) as client:
    result = client.get("/v1/documents/search", params={"q": "api"})
    assert result.json() == ["API 指南"]
    print(result.json())
