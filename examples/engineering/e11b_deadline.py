import asyncio


async def load(gate: asyncio.Semaphore, deadline: float, cleanup: list[str]) -> str:
    async with asyncio.timeout_at(deadline):
        async with gate:
            try:
                await asyncio.Event().wait()  # 模拟下游尚未应答
                return "ok"
            finally:
                cleanup.append("release")


async def main() -> None:
    loop = asyncio.get_running_loop()
    gate = asyncio.Semaphore(1)
    cleanup = []
    try:
        await load(gate, loop.time() + 0.05, cleanup)
    except TimeoutError:
        print("超时", cleanup, "占用", gate.locked())
    async with gate:
        try:
            await load(gate, loop.time() + 0.05, cleanup)
        except TimeoutError:
            print("排队超时", cleanup)
    print("占用", gate.locked())


if __name__ == "__main__":
    asyncio.run(main())
