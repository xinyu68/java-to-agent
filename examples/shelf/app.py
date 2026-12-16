import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from sqlalchemy import URL, create_engine

from .database import Base
from .routes import router


def create_app(database: Path | None = None) -> FastAPI:
    default = Path(__file__).resolve().parents[1] / "data" / "shelf.sqlite3"
    path = database or Path(os.environ.get("SHELF_DATABASE", default))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(URL.create("sqlite", database=str(path)))
        try:
            Base.metadata.create_all(engine)
            app.state.engine = engine
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="文档柜 · 教学服务", lifespan=lifespan)

    @app.middleware("http")
    async def trace(request: Request, call_next):
        request.state.request_id = uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.get("/health", tags=["运行状态"])
    def health():
        return {"ready": True}

    app.include_router(router)
    return app
