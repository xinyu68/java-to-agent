"""第 23 章的独立小服务。运行时只写临时目录，和 shelf 不共享表。"""

# region inputs
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import URL, create_engine, inspect, text


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1)
    source: str | None = None

    @field_validator("title", "body")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("请填写有效文本")
        return value


def reader(x_reader: Annotated[str, Header()]) -> str:
    if x_reader not in {"alice", "bob"}:
        raise HTTPException(403, "没有练习资格")
    return x_reader


Owner = Annotated[str, Depends(reader)]
# endregion inputs


# region schema
V1 = """
CREATE TABLE IF NOT EXISTS notes(
    id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL
)
"""


def prepare(engine):
    with engine.begin() as db:
        db.execute(text(V1))
        names = {column["name"] for column in inspect(db).get_columns("notes")}
        if "source" not in names:
            db.execute(text("ALTER TABLE notes ADD COLUMN source TEXT"))
# endregion schema


# region routes
def create_app(path: Path) -> FastAPI:
    engine = create_engine(URL.create("sqlite", database=str(path)))

    @asynccontextmanager
    async def lifespan(app):
        try:
            prepare(engine)
            yield
        finally:
            engine.dispose()

    app = FastAPI(lifespan=lifespan)

    @app.post("/documents", status_code=201)
    def create(draft: Draft, owner: Owner):
        with engine.begin() as db:
            result = db.execute(text("""
                INSERT INTO notes(owner, title, body, source)
                VALUES (:owner, :title, :body, :source)
            """), {"owner": owner, **draft.model_dump()})
            key = result.lastrowid
        return {"id": key, **draft.model_dump()}

    @app.get("/documents/{document_id}")
    def read(document_id: int, owner: Owner):
        with engine.connect() as db:
            row = db.execute(text("""
                SELECT id, title, body, source FROM notes
                WHERE id=:key AND owner=:owner
            """), {"key": document_id, "owner": owner}).mappings().one_or_none()
        if row is None:
            raise HTTPException(404, "文档不存在")
        return dict(row)

    return app
# endregion routes


# region run
if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "notes.db"
        alice = {"X-Reader": "alice"}
        with TestClient(create_app(path)) as client:
            r = client.post("/documents", headers=alice, json={"title": "A", "body": "B"})
            assert r.status_code == 201
            print(r.status_code, r.json())
            url = f"/documents/{r.json()['id']}"
        with TestClient(create_app(path)) as client:
            detail = client.get(url, headers=alice)
            other = client.get(url, headers={"X-Reader": "bob"})
            print(detail.status_code, detail.json()["body"], other.status_code)
            assert detail.json() == r.json() and other.status_code == 404
# endregion run
