import asyncio

from mcp import Client
from mcp.server import MCPServer

server = MCPServer("delivery")


@server.tool()
def query_delivery(order_id: str) -> dict[str, str]:
    """只读查询订单的发放状态。"""
    rows = {"A17": "empty", "D20": "sent", "T30": "timeout"}
    return {"order_id": order_id, "status": rows.get(order_id, "unavailable")}


async def tool_names(client):
    if client.server_capabilities.tools is None:
        return []
    names = []
    cursor = None
    seen = set()
    while True:
        if cursor in seen or len(seen) >= 32:
            raise ValueError("游标重复或页数超限")
        seen.add(cursor)
        page = await client.list_tools(cursor=cursor)
        names.extend(tool.name for tool in page.tools)
        cursor = page.next_cursor
        if cursor is None:
            return names


async def main():
    async with Client(server) as client:
        print(client.server_info.name, client.protocol_version)
        print(await tool_names(client))


if __name__ == "__main__":
    asyncio.run(main())
