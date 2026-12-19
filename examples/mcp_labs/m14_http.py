import asyncio

from mcp import Client

if __package__:
    from .m13_stdio import server
    from .mid_local import local_http
else:
    from m13_stdio import server
    from mid_local import local_http


def make_app(base):
    app = server.streamable_http_app(stateless_http=True)

    async def observe(scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            if headers.get(b"mcp-method") == b"tools/call":
                print(scope["method"], scope["path"], headers[b"mcp-name"].decode())
        await app(scope, receive, send)

    return observe


async def main():
    async with local_http(make_app) as base:
        async with Client(base + "/mcp") as client:
            print(client.protocol_version)
            result = await client.call_tool("query_delivery", {"order_id": "D20"})
            print(result.structured_content)


if __name__ == "__main__":
    asyncio.run(main())
