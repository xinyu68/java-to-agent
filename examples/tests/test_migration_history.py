"""升级恢复列定义，但不会恢复降级前写入的自定义值。"""

import asyncio

from sqlalchemy import text

from extension.schema import migrate
from extension.storage import database


def test_category_history(tmp_path):
    async def observe():
        engine, _ = database(tmp_path / "history.db")
        try:
            await migrate(engine, "docs_02")
            async with engine.begin() as conn:
                await conn.execute(
                    text("INSERT INTO lab_documents (tenant, title, category) VALUES (:t, :n, :c)"),
                    {"t": "green", "n": "旧手册", "c": "legal"},
                )
                assert await conn.scalar(text("SELECT category FROM lab_documents")) == "legal"
            await migrate(engine, "docs_01", rollback=True)
            async with engine.connect() as conn:
                assert await conn.scalar(text("SELECT title FROM lab_documents")) == "旧手册"
            await migrate(engine, "docs_02")
            async with engine.connect() as conn:
                row = (await conn.execute(text("SELECT title, category FROM lab_documents"))).one()
                assert tuple(row) == ("旧手册", "general")
        finally:
            await engine.dispose()

    asyncio.run(observe())
