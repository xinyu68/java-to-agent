"""选修。安装 adapter/requirements.txt 后再运行。"""
import asyncio

from mcp_workshop.local import endpoint
from mcp_workshop.server import make_server


async def main():
    from langchain.mcp import MCPAdapter

    async with endpoint(make_server()) as url, MCPAdapter(url) as adapter:
        tools = {item.name: item for item in await adapter.list_tools()}
        print(sorted(tools))
        selected = tools["query_delivery"]
        blocks = await selected.ainvoke({"order_id": "A17"})
        print(blocks[0]["type"], blocks[0]["text"])


if __name__ == "__main__":
    asyncio.run(main())
