"""对照同一条 SSE 的两种依赖释放时点，观察池中借出的真实连接。"""

from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import QueuePool


def run(scope):
    app = FastAPI()
    engine = create_engine(
        "sqlite://",
        poolclass=QueuePool,
        pool_size=1,
        max_overflow=0,
        connect_args={"check_same_thread": False},
    )
    marks = []

    # region scopes
    def mark(step):
        marks.append(f"{step}:{engine.pool.checkedout()}")

    def borrow():
        with engine.connect() as db:
            mark("open")
            yield db
        mark("close")

    connection = Depends(borrow, scope=scope)

    def copy_value(db=connection):
        mark("copy")
        return db.scalar(text("SELECT 7"))

    @app.get("/stream")
    def stream(value: Annotated[int, Depends(copy_value, scope=scope)], db=connection):
        mark("route")
        assert not db.closed

        def events():
            mark("first")
            yield f"data: {value}\n\n"
            mark("last")
            yield "event: done\ndata: 1\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    # endregion scopes

    try:
        with TestClient(app) as client:
            response = client.get("/stream")
            assert response.text == "data: 7\n\nevent: done\ndata: 1\n\n"
            mark("return")
        return marks
    finally:
        engine.dispose()


def verify():
    for scope in ("function", "request"):
        marks = run(scope)
        print(scope, *marks)
        chunks = (
            ["close:0", "first:0", "last:0"]
            if scope == "function"
            else ["first:1", "last:1", "close:0"]
        )
        assert marks == ["open:1", "copy:1", "route:1", *chunks, "return:0"]


if __name__ == "__main__":
    verify()
