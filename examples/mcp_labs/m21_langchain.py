"""手写一个限权适配器，依赖只使用 langchain-core 与官方 MCP SDK。"""
import asyncio

from langchain_core.tools import StructuredTool
from mcp import Client

from mcp_workshop.local import endpoint
from mcp_workshop.reader import discover, read
from mcp_workshop.server import Order, make_server


async def delivery_tool(client):
    if "query_delivery" not in await discover(client):
        raise LookupError("缺少发放工具")

    async def lookup(order_id: str):
        return await read(client, "query_delivery", order_id)

    return StructuredTool.from_function(
        coroutine=lookup, name="query_delivery", args_schema=Order,
        description="查询发放记录。超时时不能断定没有发放。",
    )


async def main():
    async with endpoint(make_server()) as url, Client(url) as client:
        tool = await delivery_tool(client)
        for order_id in ("A17", "T30"):
            print(tool.name, order_id, await tool.ainvoke({"order_id": order_id}))


if __name__ == "__main__":
    asyncio.run(main())
