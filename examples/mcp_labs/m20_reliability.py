import asyncio

from mcp import Client
from mcp.server import MCPServer

if __package__:
    from .mid_local import local_http
else:
    from mid_local import local_http

server = MCPServer("two-timeouts", log_level="WARNING")


@server.tool()
async def query_delivery(order_id: str) -> dict[str, str]:
    """T30 如实报告下游超时。A17 等待一秒后才能提供观察值。"""
    if order_id == "T30":
        return {"order_id": order_id, "status": "timeout"}
    if order_id == "A17":
        await asyncio.sleep(1)
        return {"order_id": order_id, "status": "empty"}
    return {"order_id": order_id, "status": "not_found"}


async def main():
    async with local_http(lambda base: server.streamable_http_app()) as base:
        for code, seconds in [("T30", 5), ("A17", 0.1), ("A17", 5)]:
            async with Client(base + "/mcp") as client:
                await client.list_tools()
                try:
                    async with asyncio.timeout(seconds):
                        answer = await client.call_tool("query_delivery", {"order_id": code})
                except TimeoutError:
                    print(code, "deadline", "unknown")
                else:
                    if answer.is_error:
                        print(code, "tool_error", "unknown")
                    else:
                        state = answer.structured_content["status"]
                        print(code, "reply", state)


if __name__ == "__main__":
    asyncio.run(main())
