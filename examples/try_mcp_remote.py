"""受保护的 MCP 回环服务。固定课堂身份，无真实登录或令牌。"""
import asyncio

import httpx
from mcp.client.caching import InMemoryResponseCacheStore

from mcp_labs.mid_local import local_http
from mcp_workshop.gateway import BASIC, ISSUER, USERS, Catalog, reader
from try_mcp_discovery import names


# region challenge
async def challenge(base):
    async with httpx.AsyncClient(base_url=base, trust_env=False) as http:
        # 未认证请求在到达业务路由前被拦截。只访问预期的本机元数据地址。
        response = await http.post("/mcp")
        expected = base + "/.well-known/oauth-protected-resource/mcp"
        assert response.status_code == 401
        assert f'resource_metadata="{expected}"' in response.headers["www-authenticate"]
        metadata = (await http.get(expected)).json()
        assert metadata["resource"] == base + "/mcp"
        assert ISSUER in metadata["authorization_servers"]
        statuses = [response.status_code]
        for token in ("lab-other", USERS["visitor"][0]):
            denied = await http.post("/mcp", headers={"Authorization": "Bearer " + token})
            statuses.append(denied.status_code)
        assert "insufficient_scope" in denied.headers["www-authenticate"]
        assert BASIC in denied.headers["www-authenticate"]
        return statuses
# endregion challenge


# region authorize
async def audit(alice, bob):
    call = {"order_id": "A17"}
    delivery = await alice.call_tool("query_delivery", call)
    hidden = await bob.call_tool("query_delivery", {"order_id": "B01"})
    foreign = await bob.call_tool("query_order", call)
    own = await bob.call_tool("query_order", {"order_id": "B01"})
    assert hidden.is_error and foreign.is_error
    assert not delivery.is_error and not own.is_error
    return (delivery.structured_content["status"], hidden.is_error,
            foreign.is_error, own.structured_content["status"])
# endregion authorize


# region revoke
async def revoked(base, catalog, store):
    call = {"order_id": "A17"}
    async with reader(base, "alice", store, catalog=catalog) as previous:
        before = await names(previous)
        initial_reads = catalog.reads["alice"]
        catalog.revoke_delivery("alice")
        cached = await names(previous)
        denied = await previous.call_tool("query_delivery", call)
        assert catalog.delivery_online and denied.is_error
        assert catalog.reads["alice"] == initial_reads
    async with reader(base, "alice", store, catalog=catalog) as current:
        fresh = await names(current)
        own = await current.call_tool("query_order", call)
        assert not own.is_error
        return before, cached, fresh, own.structured_content["status"]
# endregion revoke


async def main():
    catalog = Catalog()
    store = InMemoryResponseCacheStore()
    async with local_http(catalog.app) as base:
        status = await challenge(base)
        assert status == [401, 401, 403]
        print("缺凭据、资源不符、缺范围", status)
        async with reader(base, "alice", store) as alice, reader(base, "bob", store) as bob:
            outcome = await audit(alice, bob)
            print("发放、缺工具范围、跨用户、本人", outcome)
            assert outcome == ("empty", True, True, "普通")
            assert catalog.reads == {"alice": 1, "bob": 1}
        before, cached, fresh, kind = await revoked(base, catalog, store)
        print("撤权前", before, "旧缓存", cached)
        print("发放读取新增 0，新目录", fresh, "订单类型", kind)
        assert cached == before == ["query_delivery", "query_order"]
        assert fresh == ["query_order"] and kind == "普通"


if __name__ == "__main__":
    asyncio.run(main())
