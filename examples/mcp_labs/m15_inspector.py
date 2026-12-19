import asyncio

from mcp import Client

if __package__:
    from .m13_stdio import server
    from .mid_local import local_http
else:
    from m13_stdio import server
    from mid_local import local_http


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


if __name__ == "__main__":
    asyncio.run(main())
