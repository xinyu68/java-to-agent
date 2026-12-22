"""本机异步课堂。在途取消、总时限和只读重试不依赖外部 API。"""
import asyncio
from dataclasses import dataclass

from agent.domain import choices, execute, verdict


@dataclass(frozen=True)
class Limits:
    total: float = 2
    step: float = 0.5
    max_reads: int = 5


async def pick_first(options, facts):
    return options[0]


async def read(owner, order, name):
    await asyncio.sleep(0)
    return execute(owner, order, name)


# region budget
async def run(order, trace, *, pick=pick_first, observe=read, limits=Limits(), owner="alice"):
    facts = {}
    remaining = limits.max_reads
    try:
        async with asyncio.timeout(limits.total):
            while allowed := choices(facts):
                if remaining <= 0:
                    return "budget", facts
                try:
                    async with asyncio.timeout(limits.step):
                        name = await pick(tuple(allowed), dict(facts))
                except TimeoutError:
                    trace.append("pick_timeout")
                    return "unknown", facts
                if name not in allowed:
                    trace.append("blocked")
                    return "blocked", facts
                for attempt in (1, 2):
                    if remaining <= 0:
                        return "budget", facts
                    remaining -= 1
                    trace.append(f"{name}#{attempt}")
                    try:
                        async with asyncio.timeout(limits.step):
                            value = await observe(owner, order, name)
                    except TimeoutError:
                        trace.append("read_timeout")
                        if attempt == 2:
                            return "unknown", facts
                    else:
                        facts[name] = value
                        break
            return verdict(facts, 20), facts
    except TimeoutError:
        trace.append("deadline")
        return "unknown", facts
    except asyncio.CancelledError:
        trace.append("cancelled")
        raise
# endregion budget


# region cancel
async def cancel_in_flight():
    trace, entered = [], asyncio.Event()

    async def pause(owner, order, name):
        if name != "query_payment":
            return await read(owner, order, name)
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            trace.append("closed")

    task = asyncio.create_task(run("A17", trace, observe=pause))
    try:
        await asyncio.wait_for(entered.wait(), timeout=2)
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass  # 调用方确认被取消的子任务已经结束
    return trace
# endregion cancel


async def demo():
    async def slow(owner, order, name):
        if name == "query_delivery":
            await asyncio.Event().wait()
        return await read(owner, order, name)

    async def wrong(options, facts):
        return "create_ticket"

    async def slow_pick(options, facts):
        await asyncio.Event().wait()

    for options in ({}, {"pick": wrong}, {"observe": slow, "limits": Limits(step=0.05)},
                    {"observe": slow, "limits": Limits(step=0.05, max_reads=3)},
                    {"pick": slow_pick, "limits": Limits(step=0.05)}):
        trace = []
        status, _ = await run("A17", trace, **options)
        print(status, trace)
    print("cancel", await cancel_in_flight())


if __name__ == "__main__":
    asyncio.run(demo())
