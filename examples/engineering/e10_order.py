import asyncio


async def first(started, release):
    print("A 等待")
    started.set()
    await release.wait()
    print("A 完成")
    return "A"


async def second(started, release):
    await started.wait()
    print("B 完成")
    release.set()
    return "B"


async def main():
    started = asyncio.Event()
    release = asyncio.Event()
    results = await asyncio.gather(
        first(started, release),
        second(started, release),
    )
    print(results)


if __name__ == "__main__":
    asyncio.run(main())
