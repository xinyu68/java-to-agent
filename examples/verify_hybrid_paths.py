"""IDEA 将 hybrid/business 打包后可独立运行。数据库、回环地址和故障只在本次运行有效。"""
import asyncio
import json
import socket
import socketserver
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
from uuid import uuid4

import httpx

from hybrid.api import create_app
from hybrid.approval import HybridStore
from hybrid.local import BUSINESS, api_server, java_server
from hybrid.worker import tick
from production.telemetry import tracer
from verify_hybrid import replay
from verify_production_trace import database

ALICE = {"X-Demo-Key": "demo-a"}
BODY = {"orders": ["A17"], "minute": 20}


# region schema
def check_contract(spec):
    body = spec["paths"]["/tasks"]["post"]["requestBody"]
    assert body["content"]["application/json"]["schema"]["$ref"] == "#/components/schemas/Batch"
    schema = spec["components"]["schemas"]["Batch"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"orders", "minute"}
    orders = schema["properties"]["orders"]
    minute = schema["properties"]["minute"]
    assert orders["type"] == "array" and orders["items"]["type"] == "string"
    assert orders["items"]["pattern"] == "^[A-Z][0-9]{2}$"
    assert (orders["minItems"], orders["maxItems"]) == (1, 8), "orders 范围不符"
    assert (minute["type"], minute["minimum"], minute["maximum"]) == ("integer", 0, 59)


def drift(spec):
    check_contract(spec)
    copy = deepcopy(spec)
    copy["components"]["schemas"]["Batch"]["properties"]["orders"]["maxItems"] = 9
    try:
        check_contract(copy)
    except AssertionError as exc:
        assert str(exc) == "orders 范围不符"
        print("原版 1–8，漂移到 9 已检出")
    else:
        raise AssertionError("漏掉了不兼容的变更")
# endregion schema


# region samples
def check_requests(api, store):
    for value, expected in [(20.0, 422), ("20", 422), (20, 202)]:
        key = uuid4().hex
        headers = {"X-Demo-Key": "demo-b", "Idempotency-Key": key,
                   "Content-Type": "application/json"}
        raw = json.dumps({"orders": ["B01"], "minute": value}, separators=(",", ":"))
        reply = api.post("/tasks", headers=headers, content=raw.encode())
        assert reply.status_code == expected
        if expected == 422:
            error = reply.json()["detail"][0]
            assert error["loc"] == ["body", "minute"] and error["type"] == "int_type"
            print(raw, expected, error["type"])
        else:
            uid = reply.json()["task_id"]
            assert store.get("bob", uid)["body"] == {"orders": ["B01"], "minute": 20}
            print(raw, expected, "B01")
            assert api.post(f"/tasks/{uid}/cancel", headers=headers).json()["status"] == "CANCELLED"
# endregion samples


@contextmanager
def no_listener():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        yield f"http://127.0.0.1:{sock.getsockname()[1]}"


@contextmanager
def wrong_service():
    """地址指向错误的本机服务。一次立即断开，另一次超过 Java 的读超时。"""
    class OtherService(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.settimeout(2)
            data = b""
            while b"\r\n\r\n" not in data:
                piece = self.request.recv(4096)
                if not piece or len(data) > 16384:
                    return
                data += piece
            if b"idempotency-key: slow" in data.lower():
                sleep(5)

    with socketserver.TCPServer(("127.0.0.1", 0), OtherService) as wrong:
        thread = Thread(target=wrong.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{wrong.server_address[1]}"
        finally:
            wrong.shutdown()
            thread.join()


def create(api):
    reply = api.post("/tasks", json=BODY, headers={"Idempotency-Key": uuid4().hex})
    assert reply.status_code == 202
    return "/tasks/" + reply.json()["task_id"]


# region reverse
def return_path(api, store, java, wrong):
    assert api.get("/delivery/A17").json() == {"order_id": "A17", "status": "empty"}
    old = create(api)
    assert asyncio.run(tick(store, wrong, tracer())) == "SUCCEEDED"
    unavailable = api.get(old).raise_for_status().json()
    assert unavailable["results"][0]["status"] == "unavailable"
    assert unavailable["results"][0]["facts"] == {}
    new = create(api)
    assert old != new and asyncio.run(tick(store, java, tracer())) == "WAITING_APPROVAL"
    assert api.get(new).json()["results"][0]["status"] == "review"
    assert api.get(old).json() == unavailable
    print("直查 empty，回程故障 unavailable，新任务 review，旧报告未改写")
    return new
# endregion reverse


# region fresh
def fresh(api, store, java, old):
    assert api.post(old + "/cancel").json()["status"] == "CANCELLED"
    before = api.get(old).json()
    assert replay(api, old) is None
    assert api.get(old).json() == before and not before["receipts"]

    path = create(api)
    print("新任务", path)
    assert asyncio.run(tick(store, java, tracer())) == "WAITING_APPROVAL"
    final = replay(api, path)
    assert final and final["task_id"] == path.split("/")[-1]
    assert replay(api, path) is None
# endregion fresh


def verify(root, jar=BUSINESS):
    store = HybridStore(database(root))
    try:
        store.setup()
        app = create_app(store)
        drift(app.openapi())
        with wrong_service() as other, java_server(root, other, jar=jar) as outside:
            with httpx.Client(base_url=outside, headers=ALICE, timeout=10, trust_env=False) as api:
                for key, status in [("closed", 502), ("slow", 504)]:
                    response = api.post("/tasks", json=BODY, headers={"Idempotency-Key": key})
                    assert response.status_code == status, response.status_code
                    print("去程", key, response.status_code)
        with no_listener() as wrong:
            with api_server(app) as python, java_server(root, python, jar=jar) as java:
                with httpx.Client(base_url=java, headers=ALICE, timeout=10, trust_env=False) as api:
                    check_requests(api, store)
                    old = return_path(api, store, java, wrong)
                    fresh(api, store, java, old)
    finally:
        store.engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        verify(Path(folder))
