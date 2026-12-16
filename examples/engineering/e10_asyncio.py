import asyncio


async def fetch(name: str) -> str:
    print("开始", name)
    await asyncio.sleep(0.02)
    print("结束", name)
    return name


async def main() -> None:
    print("顺序")
    await fetch("A")
    await fetch("B")
    print("并发")
    result = await asyncio.gather(fetch("A"), fetch("B"))
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
