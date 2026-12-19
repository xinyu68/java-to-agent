import asyncio

from mcp import Client
from mcp.server import MCPServer

server = MCPServer("delivery")


@server.tool()
def query_delivery(order_id: str) -> dict[str, str]:
    """按订单编号只读查询发放状态。"""
    rows = {"A17": "empty", "D20": "sent", "T30": "timeout"}
    return {"order_id": order_id, "status": rows.get(order_id, "unavailable")}


async def main():
    async with Client(server) as client:
        listing = await client.list_tools()
        print([item.name for item in listing.tools])
        result = await client.call_tool("query_delivery", {"order_id": "A17"})
        print(result.structured_content)


if __name__ == "__main__":
    asyncio.run(main())
