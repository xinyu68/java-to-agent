import asyncio

from mcp import Client

from mcp_workshop.server import make_server

if __package__:
    from .m13_stdio import server
    from .mid_local import local_http
else:
    from m13_stdio import server
    from mid_local import local_http


async def check(url):
    async with Client(url) as client:
        result = await client.call_tool("query_delivery", {"order_id": "B01"})
        return "工具错误" if result.is_error else result.structured_content["status"]


async def main():
    async with local_http(lambda base: server.streamable_http_app()) as base:
        async with Client(base + "/mcp") as client:
            listing = await client.list_tools()
            tool = next(t for t in listing.tools if t.name == "query_delivery")
            print(tool.name, tool.input_schema["required"])
            for code in ("A17", "D20", "T30", "bad"):
                result = await client.call_tool(tool.name, {"order_id": code})
                status = "invalid" if result.is_error else result.structured_content["status"]
                print(code, status)
        print("单工具 B01", await check(base + "/mcp"))
    fixed = make_server("alice")
    async with local_http(lambda base: fixed.streamable_http_app(
            stateless_http=True, json_response=True)) as base:
        print("Alice B01", await check(base + "/mcp"))


if __name__ == "__main__":
    asyncio.run(main())
