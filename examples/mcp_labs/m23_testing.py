import asyncio

from mcp import Client

from mcp_workshop.local import endpoint, stdio
from mcp_workshop.reader import discover, read
from mcp_workshop.server import make_server


async def check(channel, transport):
    async with Client(transport) as client:
        names = await discover(client)
        assert "query_delivery" in names
        assert await read(client, "query_delivery", "A17") == "empty"
        assert await read(client, "query_delivery", "D20") == "sent"
        for args in ({"order_id": "bad"}, {"order_id": "A17", "owner": "bob"},
                     {"order_id": "B01"}):
            reply = await client.call_tool("query_delivery", args)
            assert reply.is_error and reply.structured_content is None
        print(channel, client.protocol_version, "通过")


async def main():
    await check("进程内", make_server())
    await check("stdio", stdio())
    async with endpoint(make_server()) as url:
        await check("HTTP", url)


if __name__ == "__main__":
    asyncio.run(main())
