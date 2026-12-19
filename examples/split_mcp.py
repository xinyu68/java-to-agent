"""选修。把四项能力分配给三个本机 HTTP 服务，按工具名路由。"""
import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client

from agent.domain import READS
from agent.flow import build, config, initial
from mcp_workshop.local import endpoint
from mcp_workshop.reader import discover, make_observer
from mcp_workshop.server import make_server


async def main():
    with TemporaryDirectory() as folder:
        async with AsyncExitStack() as stack:
            routes = {}
            groups = [("query_order", "query_payment"), ("query_delivery",), ("search_rules",)]
            for group in groups:
                url = await stack.enter_async_context(endpoint(make_server(only=group)))
                client = await stack.enter_async_context(Client(url))
                names = await discover(client)
                if names != set(group) or names.intersection(routes):
                    raise ValueError("工具缺失或重名")
                routes.update(dict.fromkeys(names, client))
            assert set(routes) == set(READS)
            graph = build(InMemorySaver(), Path(folder) / "tickets.db",
                          observer=make_observer("alice", routes))
            state = await graph.ainvoke(initial("three", "alice", "A17", 5), config("three"))
            print(len(groups), "个服务", len(routes), "个工具")
            print(state["status"], state["facts"]["search_rules"]["id"])


if __name__ == "__main__":
    asyncio.run(main())
