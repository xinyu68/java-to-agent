import asyncio
from contextlib import AsyncExitStack
from time import monotonic_ns

from mcp import Client
from mcp.server import MCPServer

if __package__:
    from .mid_local import local_http
else:
    from mid_local import local_http

server = MCPServer("two-timeouts", log_level="WARNING")


@server.tool()
async def query_delivery(order_id: str) -> dict[str, str]:
    """T30 如实报告下游超时。A17 等待一秒后才能提供观察值。"""
    if order_id == "T30":
        return {"order_id": order_id, "status": "timeout"}
    if order_id == "A17":
        await asyncio.sleep(1)
        return {"order_id": order_id, "status": "empty"}
    return {"order_id": order_id, "status": "not_found"}


# region deadline
def now_ms():
    return monotonic_ns() // 1_000_000


async def bounded(prepare, fetch, *, total=1500, reserve=100, pause=200, minimum=400,
                  clock=now_ms, sleep=asyncio.sleep):
    end = clock() + total - reserve
    if total - reserve < minimum:
        return "budget"
    try:
        async with asyncio.timeout((total - reserve) / 1000):
            await prepare()  # 等待、建连与发现也占用同一份时间
            for attempt in (1, 2):
                remaining = end - clock()
                if remaining < minimum:
                    return "budget"
                limit = min(500, remaining)
                try:
                    async with asyncio.timeout(limit / 1000):
                        return await fetch(limit)
                except TimeoutError:
                    if attempt == 2:
                        return "deadline"
                    if end - clock() - pause < minimum:
                        return "budget"
                    await sleep(pause / 1000)
    except TimeoutError:
        return "deadline"
# endregion deadline


# region simulated
async def simulate(queued):
    elapsed = 0
    attempts = []

    async def prepare():
        nonlocal elapsed
        elapsed += queued

    async def wait(seconds):
        nonlocal elapsed
        elapsed += round(seconds * 1000)

    async def fetch(limit):
        nonlocal elapsed
        attempts.append(limit)
        if len(attempts) == 1:
            elapsed += 500
            raise TimeoutError
        return "empty"

    result = await bounded(prepare, fetch, clock=lambda: elapsed, sleep=wait)
    return result, attempts
# endregion simulated


async def main():
    for queued in (300, 301):
        print("排队", queued, *await simulate(queued))
    async with local_http(lambda base: server.streamable_http_app()) as base:
        async with AsyncExitStack() as stack:
            active = Client(base + "/mcp")

            async def prepare():
                await stack.enter_async_context(active)
                await active.list_tools()

            async def fetch(limit):
                reply = await active.call_tool("query_delivery", {"order_id": "T30"},
                                               read_timeout_seconds=limit / 1000)
                return "tool_error" if reply.is_error else reply.structured_content["status"]

            print("同一预算内建连、发现并查询", await bounded(prepare, fetch, total=5000))
        for code, seconds in [("T30", 5), ("A17", 0.1), ("A17", 5)]:
            async with Client(base + "/mcp") as client:
                await client.list_tools()
                try:
                    async with asyncio.timeout(seconds):
                        answer = await client.call_tool("query_delivery", {"order_id": code})
                except TimeoutError:
                    print(code, "deadline", "unknown")
                else:
                    if answer.is_error:
                        print(code, "tool_error", "unknown")
                    else:
                        state = answer.structured_content["status"]
                        print(code, "reply", state)


if __name__ == "__main__":
    asyncio.run(main())
