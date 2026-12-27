"""先启动两个 Java 工程。此 MCP 练习只为合成身份 Alice 提供只读服务。"""
import asyncio

import httpx
from mcp import Client

from hybrid.bridge import check_delivery_schema, delivery_payload, routed
from mcp_workshop.server import Result
from multi_case.graph import Batch, build, run


# region direct
async def direct_status(order):
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8021", trust_env=False) as api:
        reply = await api.get(f"/delivery/{order}", headers={"X-Demo-Key": "demo-a"})
    if reply.status_code == 404:
        return "not_found"
    row = reply.raise_for_status().json()
    assert row["order_id"] == order
    return row["status"]
# endregion direct


async def main():
    async with Client("http://127.0.0.1:8022/mcp", mode="legacy") as client:
        page = await client.list_tools()
        tool = next(t for t in page.tools if t.name == "query_delivery")
        check_delivery_schema(tool)
        print("query_delivery", list(tool.input_schema["properties"]))
        for order, expected in [("A17", "empty"), ("D20", "sent"),
                                ("T30", "timeout"), ("B01", "not_found")]:
            reply = await client.call_tool(tool.name, {"order_id": order})
            raw = delivery_payload(reply)
            result = Result.model_validate(raw)
            assert result.order_id == order and result.status == expected
            direct = await direct_status(order)
            assert result.status == direct
            print(order, result.status)
        async with routed("alice", "http://127.0.0.1:8021", delivery_mcp=client) as tools:
            batch = Batch(orders=["A17", "T30"], minute=20)
            rows = await run(build(tools), batch)
            statuses = [r["status"] for r in rows]
            assert statuses == ["review", "unknown"], rows
            print("LangGraph + Java MCP", *statuses)


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), 20))
