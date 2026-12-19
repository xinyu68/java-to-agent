"""PyCharm 运行。在临时库中完成 01 → 02 → 01 → 02，并检查旧行。"""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import inspect, text

from extension.schema import migrate
from extension.storage import database


async def exercise(target: Path | str):
    engine, _ = database(target)
    try:
        await migrate(engine, "docs_01")
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO lab_documents (tenant, title) VALUES (:tenant, :title)"),
                {"tenant": "green", "title": "旧手册"},
            )
        for rollback in (False, True, False):
            revision = "docs_01" if rollback else "docs_02"
            await migrate(engine, revision, rollback=rollback)
            async with engine.connect() as conn:
                version = await conn.scalar(text("SELECT version_num FROM alembic_version"))
                columns = await conn.run_sync(lambda c: inspect(c).get_columns("lab_documents"))
                assert ("category" in {col["name"] for col in columns}) == (not rollback)
                row = (await conn.execute(text("SELECT * FROM lab_documents"))).mappings().one()
                print(version, row["title"], row.get("category", "无分类列"))
                assert version == revision and row["title"] == "旧手册"
                if not rollback:
                    assert row["category"] == "general"
    finally:
        await engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(exercise(Path(directory) / "upgrade.db"))
