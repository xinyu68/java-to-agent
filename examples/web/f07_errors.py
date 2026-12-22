"""只读接口的三种异常路径，使用一次请求一个编号关联日志。"""

from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from starlette.exceptions import HTTPException as StarletteHTTPException

app = FastAPI()


class MissingDocument(Exception):
    pass


def find(document_id: int):
    if document_id != 7:
        raise MissingDocument(document_id)
    return {"title": "指南"}


@app.get("/documents/{document_id}")
def detail(document_id: int):
    return find(document_id)


@app.middleware("http")
async def trace(request: Request, call_next):
    request.state.request_id = uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


def failure(request, status, code, *, headers=None, **extra):
    body = {"code": code, "request_id": request.state.request_id, **extra}
    return JSONResponse(body, status_code=status, headers=headers)


@app.exception_handler(MissingDocument)
async def missing(request: Request, exc: MissingDocument):
    return failure(request, 404, "DOC_MISSING", document_id=exc.args[0])


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    fields = [{"loc": field["loc"], "type": field["type"]} for field in exc.errors()]
    return failure(request, 422, "INVALID_INPUT", fields=fields)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return failure(request, exc.status_code, "HTTP_ERROR", headers=exc.headers)


if __name__ == "__main__":
    with TestClient(app) as client:
        for result in (
            client.get("/documents/8"),
            client.get("/documents/oops"),
            client.post("/documents/7"),
        ):
            print(result.status_code, result.json(), result.headers.get("Allow"))
            assert result.json()["request_id"] == result.headers["X-Request-ID"]
