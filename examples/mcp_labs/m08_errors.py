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


async def inspect_delivery(client, code):
    try:
        result = await client.call_tool("query_delivery", {"order_id": code})
    except TimeoutError:
        return "通信超时"
    if result.is_error:
        return "工具失败"
    item = result.structured_content
    if (not isinstance(item, dict) or item.get("order_id") != code
            or item.get("status") not in ("timeout", "sent", "empty")):
        return "结果不可用"
    return "状态未知" if item["status"] == "timeout" else item["status"]


async def main():
    async with Client(server) as client:
        for code in ("A17", "T30", "B01"):
            print(code, await inspect_delivery(client, code))


if __name__ == "__main__":
    asyncio.run(main())
