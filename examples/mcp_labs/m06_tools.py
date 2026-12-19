import asyncio
from typing import Annotated

from mcp import Client
from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

server = MCPServer("delivery")
OrderId = Annotated[str, Field(description="订单号，如 A17", pattern=r"^[A-Z][0-9]{2}$")]


@server.tool(name="query_delivery", annotations=ToolAnnotations(readOnlyHint=True))
def lookup(order_id: OrderId) -> dict[str, str]:
    """查询订单的发放结果。empty 表示未查到记录，timeout 表示状态未知。"""
    rows = {"A17": "empty", "D20": "sent", "T30": "timeout"}
    return {"order_id": order_id, "status": rows.get(order_id, "unavailable")}


async def main():
    async with Client(server) as client:
        tool = (await client.list_tools()).tools[0]
        print(tool.name)
        print(tool.description)
        print(tool.input_schema["required"])
        print(tool.input_schema["properties"]["order_id"]["pattern"])
        print(tool.annotations.read_only_hint)


if __name__ == "__main__":
    asyncio.run(main())
