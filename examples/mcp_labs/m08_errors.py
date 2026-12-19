import asyncio

from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

server = MCPServer("delivery", log_level="WARNING")


@server.tool()
def query_delivery(order_id: str) -> dict[str, str]:
    """只读查询，未得到下游响应时保留 timeout。"""
    visible = {"A17": "empty", "D20": "sent", "T30": "timeout"}
    if order_id not in visible:
        raise ToolError("订单不可用")
    return {"order_id": order_id, "status": visible[order_id]}


async def main():
    async with Client(server) as client:
        for code in ("A17", "T30", "B01"):
            result = await client.call_tool("query_delivery", {"order_id": code})
            if result.is_error:
                print(code, "工具失败", result.content[0].text)
                continue
            status = result.structured_content["status"]
            print(code, "收到结果", status)


if __name__ == "__main__":
    asyncio.run(main())
