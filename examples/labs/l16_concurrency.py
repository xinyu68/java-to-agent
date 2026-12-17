import asyncio


async def main():
    slots = asyncio.Semaphore(2)
    active = peak = 0

    async def ask(i):
        nonlocal active, peak
        async with slots:
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0.01)
                return i * 10
            finally:
                active -= 1

    async with asyncio.timeout(1):
        results = await asyncio.gather(*(ask(i) for i in range(5)))
    print(results)
    print("峰值", peak, "剩余", active)


if __name__ == "__main__":
    asyncio.run(main())
