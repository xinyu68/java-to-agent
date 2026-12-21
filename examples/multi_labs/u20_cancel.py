"""一条分支失败后，等待另一条分支归还本地许可。无网络和模型调用。"""
import asyncio


async def exercise():
    slots = asyncio.BoundedSemaphore(1)
    started = asyncio.Event()
    events = []

    async def fetch():
        async with slots:
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                events.append("读取收尾")

    async def check():
        await started.wait()
        raise ValueError("订单冲突")

    try:
        async with asyncio.TaskGroup() as group:
            reading = group.create_task(fetch())
            group.create_task(check())
    except* ValueError as errors:
        events.append(str(errors.exceptions[0]))
    return events, reading.cancelled(), slots.locked()


if __name__ == "__main__":
    print(asyncio.run(exercise()))
