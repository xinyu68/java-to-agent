import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing


async def pages() -> AsyncIterator[str]:
    try:
        for number in range(1, 4):
            await asyncio.sleep(0)
            yield f"第 {number} 页"
    finally:
        print("已释放分页资源")


async def main() -> None:
    async with aclosing(pages()) as stream:
        async for page in stream:
            print(page)
            if page == "第 2 页":
                break
    print("离开读取范围")


if __name__ == "__main__":
    asyncio.run(main())
