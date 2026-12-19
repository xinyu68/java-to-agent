"""在独立课堂应用中增加 GET /tasks，不修改第十篇已有接口。"""
from typing import Annotated

from fastapi import Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from agent.api import identity
from hybrid.api import create_app

from .query import InvalidCursor, list_tasks


class PageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: str = Field(default="2", pattern=r"^([1-9]|[1-4][0-9]|50)$")
    cursor: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class Summary(BaseModel):
    task_id: str
    created: float
    status: str


class Page(BaseModel):
    items: list[Summary]
    next_cursor: str | None


def history_app(store):
    app = create_app(store)

    @app.get("/tasks", response_model=Page)
    def history(request: Request, params: Annotated[PageQuery, Query()],
                x_demo_key: Annotated[list[str] | None, Header()] = None):
        if not x_demo_key or len(x_demo_key) != 1:
            raise HTTPException(401, "需要唯一的课堂身份")
        owner = identity(x_demo_key[0])
        for key in request.query_params:
            if len(request.query_params.getlist(key)) != 1:
                raise HTTPException(422, "参数不能重复")
        try:
            return list_tasks(store, owner, int(params.limit), params.cursor)
        except InvalidCursor:
            raise HTTPException(422, "游标不可用") from None

    return app
