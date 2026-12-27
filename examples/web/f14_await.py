"""只读一个值，分别在会话内外等待，观察借出的连接数。"""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


async def compare(path):
    url = URL.create("sqlite+aiosqlite", database=str(path))
    engine = create_async_engine(url, pool_size=2, max_overflow=0)
    sessions = async_sessionmaker(engine)

    async def summarize(title):
        await asyncio.sleep(0)
        print(title, "等待时占用", engine.pool.checkedout())

    try:
        async with sessions() as session:
            title = await session.scalar(text("SELECT '规范'"))
            await summarize(title)

        async with sessions() as session:
            title = await session.scalar(text("SELECT '规范'"))
        await summarize(title)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        asyncio.run(compare(Path(folder) / "demo.db"))
