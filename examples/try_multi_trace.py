"""把同一批输入交给不同策略。只让一笔订单收到错误编号，其余走本地 MCP。"""
import asyncio
from types import SimpleNamespace

from mcp import Client

from mcp_workshop.server import make_server
from multi_case.graph import Batch, build, run
from multi_case.team import MODES


# region batch
async def investigate(mode, wrong=False):
    batch = Batch(orders=["P40", "T30", "P40"], minute=20)
    async with Client(make_server("alice")) as real:
        async def call(name, args):
            if wrong and args["order_id"] == "P40" and name == "query_order":
                data = {"order_id": "A17", "status": "普通"}
                return SimpleNamespace(is_error=False, structured_content=data)
            return await real.call_tool(name, args)

        graph = build(SimpleNamespace(call_tool=call), mode)
        return await run(graph, batch)
# endregion batch


async def main():
    for mode in MODES:
        for wrong in (False, True):
            rows = await investigate(mode, wrong)
            print(mode, "错单" if wrong else "正常")
            for row in rows:
                steps = row["trace"]
                reads = [step["tool"] for step in steps if "tool" in step]
                errors = [step["error"] for step in steps if "error" in step]
                print(row["order"], row["status"], len(reads), len(steps) - len(reads), errors)


if __name__ == "__main__":
    asyncio.run(main())
