"""演示进程存活、是否接收新工作与资源释放的区别。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient


@asynccontextmanager
async def lifespan(app):
    app.state.ready = True
    try:
        yield
    finally:
        app.state.ready = False
        print("释放资源")


app = FastAPI(lifespan=lifespan)


@app.get("/live")
def live():
    return {"alive": True}


@app.get("/ready")
def ready():
    if not app.state.ready:
        raise HTTPException(503, "停止接收新任务")
    return {"ready": True}


if __name__ == "__main__":
    with TestClient(app) as client:
        for value in (True, False):
            app.state.ready = value
            print(client.get("/live").status_code, client.get("/ready").status_code)
