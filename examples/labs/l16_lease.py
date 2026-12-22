import asyncio
from contextlib import aclosing


async def experiment():
    slot = asyncio.BoundedSemaphore(1)
    waiting = asyncio.Event()
    active, trace = 0, []

    async def source(name):
        nonlocal active
        if name == "B":
            waiting.set()
        async with slot:
            active += 1
            owner = asyncio.current_task()
            trace.append(name + "进入")
            try:
                yield "首段"
            finally:
                assert asyncio.current_task() is owner
                active -= 1
                trace.append(name + "退出")

    async def consume_b():
        async with aclosing(source("B")) as stream:
            await anext(stream)

    async with aclosing(source("A")) as a:
        print(await anext(a))
        task = asyncio.create_task(consume_b())
        await waiting.wait()
        assert slot.locked() and not task.done()
        trace.append("B等待")
    await task
    return trace, active


if __name__ == "__main__":
    print(asyncio.run(experiment()))
