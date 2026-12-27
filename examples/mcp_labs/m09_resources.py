import asyncio
import json

from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError

URI = "rules://orders/delivery"


def library(rows, allowed):
    server = MCPServer("rules", log_level="WARNING")

    @server.resource("rules://guide/index", mime_type="text/plain")
    def index() -> str:
        return "可用主题为 delivery 和 presale。"

    @server.resource("rules://orders/{topic}", mime_type="application/json")
    def rule(topic: str) -> str:
        if topic not in rows or topic not in allowed:
            raise ResourceError("主题不可用")
        return json.dumps(rows[topic], ensure_ascii=False)

    return server


async def resolve(client, uri, expected=None):
    result = await client.read_resource(uri)
    row = json.loads(result.contents[0].text)
    if expected is not None and row["version"] != expected:
        return "旧引用已失效"
    return row["text"]


async def main():
    rows = {
        "delivery": {"version": 1, "text": "普通订单允许延迟 15 分钟。"},
        "presale": {"version": 1, "text": "预售订单按约定发货日核对。"},
    }
    allowed = set(rows)
    async with Client(library(rows, allowed)) as client:
        items = await client.list_resources()
        before = await client.list_resource_templates()
        print(str(items.resources[0].uri), before.resource_templates[0].uri_template)
        print("v1", await resolve(client, URI, 1))
        rows["delivery"] = {"version": 2, "text": "普通订单允许延迟 20 分钟。"}
        after = await client.list_resource_templates()
        print("模板相同", before.resource_templates == after.resource_templates)
        print("当前", await resolve(client, URI))
        print("指定 v1", await resolve(client, URI, 1))


if __name__ == "__main__":
    asyncio.run(main())
