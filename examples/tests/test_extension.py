"""每个测试都有自己的临时库，覆盖迁移、异步会话及身份边界。"""

import asyncio
from time import time
from unittest.mock import AsyncMock

import jwt
import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError

import try_async_orm
import try_migrations
from extension import identity
from extension.identity import audience, issuer
from extension.service import create_app
from verify_extension import headers, verify


def test_three_labs(tmp_path):
    asyncio.run(try_async_orm.exercise(tmp_path / "orm.db"))
    asyncio.run(try_migrations.exercise(tmp_path / "schema.db"))
    verify(tmp_path / "service.db")


@pytest.fixture
def api(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        yield client


def test_scope_is_a_ceiling(api):
    body = {"grant_type": "client_credentials", "scope": "write"}
    assert api.post("/token", data=body, auth=("blue-reader", "wrong")).status_code == 401
    denied = api.post("/token", data=body, auth=("blue-reader", "demo-only"))
    assert denied.status_code == 400 and denied.json() == {"error": "invalid_scope"}
    narrowed = headers(api, "blue-editor", "read")
    assert api.post("/documents", headers=narrowed, json={"titles": ["A"]}).status_code == 403


def test_client_cannot_set_tenant(api):
    writer = headers(api, "blue-editor")
    body = {"tenant": "green", "titles": ["A"]}
    assert api.post("/documents", headers=writer, json=body).status_code == 422
    assert api.post("/documents", headers=writer, json={"titles": [" "]}).status_code == 422


@pytest.mark.parametrize(
    "change",
    [
        {"aud": "other"},
        {"iss": "other"},
        {"exp": 1},
        {"sub": "absent"},
        {"scope": None},
    ],
)
def test_invalid_identity(api, change):
    now = int(time())
    claims = {
        "iss": issuer,
        "aud": audience,
        "sub": "blue-editor",
        "iat": now,
        "exp": now + 300,
        "scope": "read",
        **change,
    }
    encoded = jwt.encode(claims, api.app.state.key, algorithm="HS256")
    response = api.get("/documents/1", headers={"Authorization": f"Bearer {encoded}"})
    assert response.status_code == 401


def test_failed_cache_falls_back_to_database(api, monkeypatch):
    writer = headers(api, "blue-editor")
    url = "/documents"
    doc_id = api.post(url, headers=writer, json={"titles": ["A"]}).json()["ids"][0]
    for operation in ("get", "set"):
        monkeypatch.setattr(api.app.state.cache, operation, AsyncMock(side_effect=ConnectionError))
    result = api.get(f"{url}/{doc_id}", headers=writer)
    assert result.json() == {"id": doc_id, "title": "A", "category": "general"}
    assert result.headers["X-Lab-Cache"] == "unavailable"


# region archive
def test_archive_keeps_tenant_scope(api, monkeypatch):
    monkeypatch.setitem(identity.clients, "blue-archive", identity.Client("blue", "reader"))
    monkeypatch.setitem(identity.clients, "green-editor", identity.Client("green", "editor"))
    archive = headers(api, "blue-archive")
    blue = headers(api, "blue-editor")
    green = headers(api, "green-editor")

    def create(writer):
        result = api.post("/documents", headers=writer, json={"titles": ["手册"]})
        assert result.status_code == 201
        return f"/documents/{result.json()['ids'][0]}"

    blue_url = create(blue)
    green_url = create(green)
    assert api.get(green_url, headers=green).status_code == 200
    assert api.get(blue_url, headers=archive).status_code == 200
    assert api.get(green_url, headers=archive).status_code == 404
    assert api.post("/documents", headers=archive, json={"titles": ["C"]}).status_code == 403
    foreign = {"tenant": "green", "titles": ["C"]}
    assert api.post("/documents", headers=blue, json=foreign).status_code == 422


# endregion archive
