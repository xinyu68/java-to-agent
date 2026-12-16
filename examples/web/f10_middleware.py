import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
app = FastAPI()


@app.middleware("http")
async def trace(request: Request, call_next):
    key = uuid4().hex
    request.state.request_id = key
    start = perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("request_id=%s 请求失败", key)
        raise
    response.headers["X-Request-ID"] = key
    logger.info("%s %s %d %.2fms", key, request.url.path,
                response.status_code, (perf_counter() - start) * 1000)
    return response


@app.get("/status")
def status(request: Request):
    return {"id": request.state.request_id}


with TestClient(app) as client:
    response = client.get("/status")
    assert response.headers["X-Request-ID"] == response.json()["id"]
    print(response.headers["X-Request-ID"])
