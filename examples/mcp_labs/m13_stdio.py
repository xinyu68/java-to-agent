import asyncio
import sys
from pathlib import Path
from typing import Annotated

from mcp import Client, StdioServerParameters
from mcp.server import MCPServer
from pydantic import Field

server = MCPServer("delivery-lab", log_level="WARNING")


@server.tool()
def query_delivery(
    order_id: Annotated[str, Field(pattern=r"^[A-Z][0-9]{2}$")],
) -> dict[str, str]:
    """按订单号查询合成的发放记录。"""
    rows = {"A17": "empty", "D20": "sent", "T30": "timeout"}
    return {"order_id": order_id, "status": rows.get(order_id, "not_found")}


async def main():
    process = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve()), "--serve"],
    )
    async with Client(process) as client:
        tools = await client.list_tools()
        print([t.name for t in tools.tools])
        reply = await client.call_tool("query_delivery", {"order_id": "A17"})
        print(reply.structured_content)


if __name__ == "__main__":
    if "--serve" in sys.argv:
        server.run(transport="stdio")
    else:
        asyncio.run(main())
