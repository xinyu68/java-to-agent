"""先用一个临时字典观察 yield，不需要数据库和流式响应。"""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient


def observe(doc_id):
    app = FastAPI()
    marks = []

    def borrow():
        rows = {7: "指南"}
        marks.append("borrow")
        try:
            yield rows
        finally:
            rows.clear()
            marks.append("release")

    @app.get("/documents/{key}")
    def detail(key: int, rows: Annotated[dict, Depends(borrow)]):
        marks.append("read")
        if key not in rows:
            raise HTTPException(404, "未找到")
        return {"title": rows[key]}

    with TestClient(app) as client:
        result = client.get(f"/documents/{doc_id}")
        marks.append("returned")
        return result.status_code, marks


if __name__ == "__main__":
    for number in [7, 8]:
        status, events = observe(number)
        print(status, *events)
