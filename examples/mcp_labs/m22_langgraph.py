import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client

from agent.flow import build, config, initial
from mcp_workshop.local import stdio
from mcp_workshop.reader import make_observer


async def main():
    with TemporaryDirectory() as folder:
        async with Client(stdio()) as client:
            observer = make_observer("alice", {"query_delivery": client})
            graph = build(InMemorySaver(), Path(folder) / "demo.db", observer=observer)
            for order in ("A17", "T30"):
                data = initial(order, "alice", order, 20)
                result = await graph.ainvoke(data, config(order))
                print(order, result["status"])
                print([(x["name"], x["source"]) for x in result["events"] if x["kind"] == "tool"])


if __name__ == "__main__":
    asyncio.run(main())
