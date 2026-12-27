import asyncio


async def hold(started):
    try:
        started.set()
        await asyncio.Event().wait()
    finally:
        print("A 已清理")


async def fail(started):
    await started.wait()
    print("B 失败")
    raise ValueError("无效编号")


async def main():
    started = asyncio.Event()
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(hold(started))
            group.create_task(fail(started))
    except ExceptionGroup as errors:
        for error in errors.exceptions:
            print(type(error).__name__, error)


if __name__ == "__main__":
    asyncio.run(main())
