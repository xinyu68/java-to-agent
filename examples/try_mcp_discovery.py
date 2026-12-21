"""右键运行。两个身份共享存储，目录按授权分区，订阅工具变化。"""
import asyncio

from mcp.client.caching import InMemoryResponseCacheStore
from mcp.client.subscriptions import ToolsListChanged

from mcp_labs.mid_local import local_http
from mcp_workshop.gateway import VERSION, Catalog, reader


# region names
async def names(client, mode="use"):
    result = await client.list_tools(cache_mode=mode)
    if result.next_cursor is not None:
        raise ValueError("本例只支持单页目录")
    return sorted(tool.name for tool in result.tools)
# endregion names


# region listen
async def watch(alice, bob, catalog):
    async with alice.listen(tools_list_changed=True) as sub:
        if not sub.honored.tools_list_changed:
            raise RuntimeError("未确认工具变更订阅")
        initial = await names(alice, "refresh")
        again = await names(alice)
        assert initial == again and catalog.fetches["alice"] == 1
        other = await names(bob)
        assert other == ["query_order"]
        await catalog.change(False)
        async with asyncio.timeout(5):
            event = await anext(sub)
        assert isinstance(event, ToolsListChanged)
        updated = await names(alice)
        return initial, updated, other
# endregion listen


async def main():
    catalog = Catalog()
    store = InMemoryResponseCacheStore()
    async with local_http(catalog.app) as base:
        async with reader(base, "alice", store) as alice, reader(base, "bob", store) as bob:
            assert alice.protocol_version == bob.protocol_version == VERSION
            initial, updated, other = await watch(alice, bob, catalog)
            print("Alice", initial, "→", updated)
            print("Bob 变更前", other)
            print("服务端列举次数", dict(catalog.fetches))
            assert initial == ["query_delivery", "query_order"]
            assert updated == other == ["query_order"]
            assert catalog.fetches == {"alice": 2, "bob": 1}


if __name__ == "__main__":
    asyncio.run(main())
