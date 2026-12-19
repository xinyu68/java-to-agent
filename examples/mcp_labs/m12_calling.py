import asyncio
import sys
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

server = MCPServer("delivery", log_level="WARNING")


@server.tool()
def query_delivery(order_id: str) -> dict[str, str]:
    """读取发放状态，不可见时拒绝。"""
    rows = {"A17": "empty", "D20": "sent", "T30": "timeout"}
    if order_id not in rows:
        raise ToolError("订单不可用")
    return {"order_id": order_id, "status": rows[order_id]}


async def main():
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).resolve()), "--serve"],
    )
    async with Client(params, read_timeout_seconds=10) as client:
        names = [tool.name for tool in (await client.list_tools()).tools]
        if "query_delivery" not in names:
            raise RuntimeError("缺少约定的工具")
        print("发现", names)
        for code in ("A17", "D20", "T30", "B01"):
            result = await client.call_tool("query_delivery", {"order_id": code})
            if result.is_error:
                print(code, "不可用")
                continue
            data = result.structured_content
            if not isinstance(data, dict) or data.get("order_id") != code:
                raise ValueError("结果缺失或订单号不匹配")
            print(code, data["status"])


if __name__ == "__main__":
    if "--serve" in sys.argv:
        server.run(transport="stdio")
    else:
        asyncio.run(main())
