import asyncio

from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError

server = MCPServer("rules")


@server.resource("rules://guide/index", mime_type="text/plain")
def index() -> str:
    return "可用主题为 delivery 和 presale。"


@server.resource("rules://orders/{topic}", mime_type="text/plain")
def rule(topic: str) -> str:
    rows = {
        "delivery": "A1 普通订单允许延迟 15 分钟。",
        "presale": "A2 预售订单按约定发货日核对。",
    }
    if topic not in rows:
        raise ResourceError("主题不可用")
    return rows[topic]


async def main():
    async with Client(server) as client:
        items = await client.list_resources()
        templates = await client.list_resource_templates()
        print(items.resources[0].uri)
        print(templates.resource_templates[0].uri_template)
        result = await client.read_resource("rules://orders/delivery")
        print(result.contents[0].mime_type, result.contents[0].text)


if __name__ == "__main__":
    asyncio.run(main())
