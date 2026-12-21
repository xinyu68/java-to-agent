"""合成用户与回环服务。并发测试用事件控制先后，不依赖 sleep。"""
import asyncio

import pytest
from mcp import Client
from mcp.client.caching import CacheConfig, InMemoryResponseCacheStore
from mcp.client.subscriptions import ListenNotSupportedError, ToolsListChanged

import try_mcp_discovery
import try_mcp_remote
from mcp_labs.mid_local import local_http
from mcp_workshop.gateway import Catalog, ScopedServer, reader
from mcp_workshop.server import make_server
from try_mcp_discovery import names


def test_two_partitions_and_refresh():
    asyncio.run(try_mcp_discovery.main())


def test_audience_scope_and_ownership():
    asyncio.run(try_mcp_remote.main())


def test_partition_must_be_explicit():
    with pytest.raises(ValueError):
        CacheConfig(store=InMemoryResponseCacheStore())


def test_cached_listing_cannot_grant_execution():
    async def check():
        catalog = Catalog()
        async with local_http(catalog.app) as base:
            async with reader(base, "alice", InMemoryResponseCacheStore()) as client:
                assert "query_delivery" in await names(client)
                await catalog.change(False)
                # 刻意不订阅，当前缓存仍展示旧目录。
                assert "query_delivery" in await names(client)
                denied = await client.call_tool("query_delivery", {"order_id": "A17"})
                assert denied.is_error and not catalog.reads
                assert await names(client, "refresh") == ["query_order"]
                await catalog.change(True)
                assert "query_delivery" in await names(client, "bypass")
                assert await names(client) == ["query_order"]

    asyncio.run(check())


def test_notification_overtakes_old_fetch(monkeypatch):
    async def check():
        catalog = Catalog()
        captured, resume = asyncio.Event(), asyncio.Event()
        original = ScopedServer.list_tools

        async def hold(server):
            snapshot = await original(server)
            if not captured.is_set():
                captured.set()
                await resume.wait()
            return snapshot

        monkeypatch.setattr(ScopedServer, "list_tools", hold)
        async with local_http(catalog.app) as base:
            async with reader(base, "alice", InMemoryResponseCacheStore()) as client:
                async with client.listen(tools_list_changed=True) as sub:
                    # region race
                    async with asyncio.timeout(6), asyncio.TaskGroup() as group:
                        old = group.create_task(names(client, "refresh"))
                        try:
                            await captured.wait()
                            await catalog.change(False)
                            assert isinstance(await anext(sub), ToolsListChanged)
                        finally:
                            resume.set()
                    assert "query_delivery" in old.result()
                    assert await names(client) == ["query_order"]
                    assert catalog.fetches["alice"] == 2
                    # endregion race

    asyncio.run(check())


def test_concurrent_users_and_renewal():
    async def check():
        catalog = Catalog()
        shared = InMemoryResponseCacheStore()
        async with local_http(catalog.app) as base:
            async with reader(base, "alice", shared) as a, reader(base, "bob", shared) as b:
                left, right = await asyncio.gather(names(a), names(b))
                assert left == ["query_delivery", "query_order"] and right == ["query_order"]
                assert (await a.call_tool("query_order", {"order_id": "A17", "owner": "bob"})).is_error
                assert not catalog.reads
            # 没有订阅者时发生变更。重连后强制回源，不能等待已经错过的事件。
            await catalog.change(False)
            async with reader(base, "alice", shared) as a:
                async with a.listen(tools_list_changed=True) as sub:
                    assert sub.honored.tools_list_changed
                    assert await names(a, "refresh") == ["query_order"]

    asyncio.run(check())


def test_legacy_fallback():
    async def check():
        async with Client(make_server(), mode="legacy") as old:
            assert old.protocol_version == "2025-11-25"
            with pytest.raises(ListenNotSupportedError):
                async with old.listen(tools_list_changed=True):
                    pytest.fail("旧协议不应协商新版订阅")
            assert "query_delivery" in await names(old, "refresh")

    asyncio.run(check())
