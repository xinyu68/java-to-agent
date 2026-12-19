"""本机文档服务。文档只允许追加，便于单独验证读缓存的身份边界。"""

import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fakeredis.aioredis import FakeRedis
from fastapi import FastAPI, HTTPException, Request, Response, Security
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError

from .identity import Client, authorize, router
from .schema import migrate
from .storage import database, find_document, save_batch

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    titles: list[Title] = Field(min_length=1, max_length=30)


class Details(BaseModel):
    id: int
    title: str
    category: str


def create_app(target: Path | str, redis_url: str | None = None):
    @asynccontextmanager
    async def lifespan(app):
        engine, sessions = database(target)
        cache = Redis.from_url(redis_url) if redis_url else FakeRedis()
        app.state.sessions = sessions
        app.state.cache = cache
        app.state.key = secrets.token_bytes(32)
        app.state.namespace = secrets.token_hex(8)
        try:
            # 实验只启动一个服务进程。正式环境由单独发布步骤迁移一次。
            await migrate(engine)
            yield
        finally:
            await cache.aclose()
            await engine.dispose()

    app = FastAPI(title="文档进阶实验", lifespan=lifespan)
    app.include_router(router)

    @app.post("/documents", status_code=201)
    async def write(
        batch: Batch,
        request: Request,
        client: Annotated[Client, Security(authorize, scopes=["write"])],
    ):
        async with request.app.state.sessions() as session:
            try:
                ids = await save_batch(session, client.tenant, batch.titles)
            except IntegrityError as exc:
                raise HTTPException(409, "同租户标题重复，整批未写入") from exc
        return {"ids": ids}

    @app.get("/documents/{doc_id}")
    async def read(
        doc_id: int,
        request: Request,
        response: Response,
        client: Annotated[Client, Security(authorize, scopes=["read"])],
    ) -> Details:
        state = request.app.state
        key = f"docs:{state.namespace}:{client.tenant}:{doc_id}"
        try:
            cached = await state.cache.get(key)
        except RedisError:
            cached = None
        if cached is not None:
            response.headers["X-Lab-Cache"] = "hit"
            return Details.model_validate_json(cached)
        async with state.sessions() as session:
            row = await find_document(session, client.tenant, doc_id)
            if row is None:
                raise HTTPException(404, "未找到文档")
            detail = Details.model_validate(row, from_attributes=True)
        try:
            await state.cache.set(key, detail.model_dump_json(), ex=60)
            response.headers["X-Lab-Cache"] = "miss"
        except RedisError:
            response.headers["X-Lab-Cache"] = "unavailable"
        return detail

    return app
