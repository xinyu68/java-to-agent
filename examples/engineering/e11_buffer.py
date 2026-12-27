import asyncio


async def produce(queue, offered, fifth):
    for number in range(1, 21):
        offered.append(number)
        if number == 5:
            fifth.set()
        await queue.put(number)
    await queue.put(None)


async def consume(queue, release, finished):
    while True:
        number = await queue.get()
        try:
            if number is None:
                return
            await release.wait()
            finished.append(number)
        finally:
            queue.task_done()


async def main():
    queue = asyncio.Queue(maxsize=3)
    release = asyncio.Event()
    fifth = asyncio.Event()
    offered = []
    finished = []

    async with asyncio.TaskGroup() as group:
        group.create_task(produce(queue, offered, fifth))
        group.create_task(consume(queue, release, finished))
        await fifth.wait()
        print("上游已交出", offered)
        print("队列中", queue.qsize())
        print("已完成", len(finished))
        release.set()

    await queue.join()
    print("最终完成", len(finished))


if __name__ == "__main__":
    asyncio.run(main())
