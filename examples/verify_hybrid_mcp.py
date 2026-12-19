"""先启动两个 Java 工程。此 MCP 练习只为合成身份 Alice 提供只读服务。"""
import asyncio
import json

from mcp import Client

from hybrid.bridge import routed
from mcp_workshop.server import Result
from multi_case.graph import Batch, build, run


async def main():
    async with Client("http://127.0.0.1:8022/mcp", mode="legacy") as client:
        page = await client.list_tools()
        tool = next(t for t in page.tools if t.name == "query_delivery")
        assert "order_id" in tool.input_schema["properties"]
        print("query_delivery", list(tool.input_schema["properties"]))
        for order, expected in [("A17", "empty"), ("D20", "sent"),
                                ("T30", "timeout"), ("B01", "not_found")]:
            reply = await client.call_tool(tool.name, {"order_id": order})
            assert not reply.is_error and len(reply.content) == 1
            raw = json.loads(reply.content[0].text)
            result = Result.model_validate(raw)
            assert result.order_id == order and result.status == expected
            print(order, result.status)
        async with routed("alice", "http://127.0.0.1:8021", delivery_mcp=client) as tools:
            batch = Batch(orders=["A17", "T30"], minute=20)
            rows = await run(build(tools), batch)
            statuses = [r["status"] for r in rows]
            assert statuses == ["review", "unknown"], rows
            print("LangGraph + Java MCP", *statuses)


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), 20))
