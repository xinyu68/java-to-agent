"""独立运行，观察的是 ASGI 发送边界，不需要打开端口。"""

from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient


# region observer
class Observe:
    def __init__(self, app, trace):
        self.app, self.trace = app, trace

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        self.trace.append("enter")

        async def capture(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).append(
                    (b"x-request-id", request_id.encode("ascii"))
                )
                self.trace.append(f"start:{message['status']}")
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                self.trace.append("end")

        await self.app(scope, receive, capture)


# endregion observer


# region route
class MarkRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def marked(request: Request):
            request.app.state.trace.append("matched")
            return await original(request)

        return marked


# endregion route


class Missing(Exception):
    pass


# region errors
def install_errors(app):
    def failure(request, status, code, fields):
        content = {"code": code, "fields": fields, "id": request.state.request_id}
        return JSONResponse(content, status_code=status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        fields = [{"loc": e["loc"], "type": e["type"]} for e in exc.errors()]
        return failure(request, 422, "INVALID_INPUT", fields)

    @app.exception_handler(Missing)
    async def missing(request: Request, exc: Missing):
        return failure(request, 404, "DOC_MISSING", [])


# endregion errors


def build(trace):
    app = FastAPI()
    app.state.trace = trace
    install_errors(app)
    router = APIRouter(route_class=MarkRoute)

    @router.get("/docs/{key}")
    async def detail(key: int):
        trace.append("handler")
        if key != 7:
            raise Missing()
        return {"title": "指南"}

    app.include_router(router)
    # region cors
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://reader.example"],
        allow_methods=["GET"],
        allow_headers=["X-Reader"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(Observe, trace=trace)
    # endregion cors
    return app


def verify():
    trace = []
    with TestClient(build(trace)) as client:
        for key, status, label in [
            ("7", 200, ""),
            ("bad", 422, "INVALID_INPUT"),
            ("8", 404, "DOC_MISSING"),
        ]:
            trace.clear()
            response = client.get(f"/docs/{key}")
            print(key, *trace)
            assert response.status_code == status
            expected = ["enter", "matched"] + ([] if key == "bad" else ["handler"])
            assert trace == expected + [f"start:{status}", "end"]
            if label:
                body = response.json()
                assert body["code"] == label and body["id"] == response.headers["X-Request-ID"]
                if key == "bad":
                    assert body["fields"] == [{"loc": ["path", "key"], "type": "int_parsing"}]
        trace.clear()
        wrong = client.post("/docs/7")
        assert wrong.status_code == 405 and "GET" in wrong.headers["allow"]
        print("POST", *trace)
        for origin, status in [("https://reader.example", 200), ("https://outside.example", 400)]:
            trace.clear()
            r = client.options(
                "/docs/7", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
            )
            assert r.status_code == status and trace == ["enter", f"start:{status}", "end"]
            print("OPTIONS", *trace)
        assert (
            client.get("/docs/7", headers={"Origin": "https://outside.example"}).status_code == 200
        )


if __name__ == "__main__":
    verify()
