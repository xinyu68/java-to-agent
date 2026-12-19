"""在 PyCharm 直接运行。先跑八题，再走人工审批；不连接外部模型。"""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from mcp import Client

from agent.bench import CASES, grade
from agent.domain import READS, Run, baseline
from agent.flow import build, config, initial
from mcp_workshop.local import endpoint
from mcp_workshop.reader import discover, make_observer
from mcp_workshop.server import make_server


async def check(path, owner):
    async with endpoint(make_server(owner)) as url, Client(url) as client:
        names = await discover(client)
        assert names == set(READS)
        observe = make_observer(owner, {name: client for name in names})
        graph = build(InMemorySaver(), path, observer=observe)
        passed = 0
        for i, case in enumerate(CASES):
            user, order, minute, expected, _, _ = case
            if user != owner:
                continue
            task = f"case-{i}"
            cfg = config(task)
            state = await graph.ainvoke(initial(task, user, order, minute), cfg)
            calls = [e["name"] for e in state["events"] if e["kind"] == "tool"]
            run = Run(state["status"], state["facts"], calls)
            assert grade(run, case)
            assert run == baseline(user, order, minute, dynamic=True)
            print(user, order, minute, run.status, len(calls))
            if expected == "review":
                assert state["__interrupt__"]
                result = await graph.ainvoke(Command(resume="approve"), cfg)
                assert result["status"] == "ticketed"
                print("人工确认后", result["status"])
            passed += 1
        return passed


async def main():
    with TemporaryDirectory() as temp:
        path = Path(temp) / "tickets.db"
        passed = await check(path, "alice") + await check(path, "bob")
        print("本地与 MCP 终态、证据、动作顺序一致", f"{passed}/{len(CASES)}")
        assert passed == len(CASES)


if __name__ == "__main__":
    asyncio.run(main())
