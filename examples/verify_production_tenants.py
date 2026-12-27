"""两家店的同名用户。宿主负责把已认证主体映射到互不复用的内部账户。"""
import asyncio
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fakeredis import FakeRedis
from fastapi import Header, HTTPException
from fastapi.testclient import TestClient

from agent.api import identity
from production.api import create_app
from production.jobs import Store
from production.worker import tick
from production_labs.p16_tenants import Principal


# region accounts
def shop_app(store, roles):
    # 这个隔离的教学库只有两个内部账户。显示名均为 alice，不作为存储键。
    sessions = {"shop-a-session": "alice", "shop-b-session": "bob"}

    def account(session: Annotated[str, Header(alias="X-Demo-Key")]):
        uid = sessions.get(session)
        if uid not in roles or "read" not in roles[uid].tools:
            raise HTTPException(403, "无读取权限")
        return uid

    def allowed(uid):
        return uid in roles and "approve" in roles[uid].tools

    app = create_app(store, can_approve=allowed)
    app.dependency_overrides[identity] = account
    return app
# endregion accounts


def verify(store):
    rights = frozenset({"read", "approve"})
    roles = {"alice": Principal("shop-a", "alice", rights),
             "bob": Principal("shop-b", "alice", rights)}
    headers = {"Idempotency-Key": "same"}
    body = {"orders": ["A17"], "minute": 20}
    a, b = ({"X-Demo-Key": key} for key in ("shop-a-session", "shop-b-session"))
    with TestClient(shop_app(store, roles)) as client, FakeRedis(decode_responses=True) as cache:
        def submit(session):
            reply = client.post("/tasks", headers={**headers, **session}, json=body)
            return "/tasks/" + reply.raise_for_status().json()["task_id"]

        first, second = submit(a), submit(b)
        assert first != second and first == submit(a) and second == submit(b)
        print("同键任务", len({first, second}))
        assert client.get(second, headers=a).status_code == client.get(first, headers=b).status_code == 404
        print("跨店读取", client.get(first, headers=b).status_code)
        for _ in range(2):
            asyncio.run(tick(store, cache))
        assert client.get(second, headers=b).json()["results"][0]["status"] == "not_found"
        assert client.get(first, headers=a).json()["status"] == "WAITING_APPROVAL"
        roles["alice"] = replace(roles["alice"], tools=frozenset({"read"}))
        denied = client.post(first + "/approve", headers=a)
        row = client.get(first, headers=a).json()
        print("撤权后", denied.status_code, row["status"], "回执", len(row["receipts"]))
        assert denied.status_code == 403 and not row["receipts"] and row["status"] == "WAITING_APPROVAL"


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        store = Store("sqlite:///" + (Path(folder) / "tenants.db").as_posix())
        try:
            store.setup()
            verify(store)
        finally:
            store.engine.dispose()
