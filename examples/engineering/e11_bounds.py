import asyncio


async def import_one(name: str, delay: float, gate: asyncio.Semaphore) -> str:
    async with gate:
        try:
            async with asyncio.timeout(0.08):
                await asyncio.sleep(delay)
                return f"{name} 完成"
        except TimeoutError:
            return f"{name} 超时"


async def main() -> None:
    gate = asyncio.Semaphore(2)
    jobs = [("A", 0.01), ("B", 0.2), ("C", 0.01)]
    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(import_one(name, delay, gate)) for name, delay in jobs]
    print([task.result() for task in tasks])


if __name__ == "__main__":
    asyncio.run(main())
