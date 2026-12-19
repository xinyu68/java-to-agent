"""PyCharm 运行。观察回滚以及三次并发读取如何共用两个连接。"""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from extension.schema import migrate
from extension.storage import database, find_document, save_batch


async def exercise(target: Path | str):
    engine, sessions = database(target)
    active = peak = 0
    both = asyncio.Event()

    @event.listens_for(engine.sync_engine, "checkout")
    def checkout(*_):
        nonlocal active, peak
        active += 1
        peak = max(active, peak)
        if active == 2:
            both.set()

    @event.listens_for(engine.sync_engine, "checkin")
    def checkin(*_):
        nonlocal active
        active -= 1

    async def read(doc_id):
        async with sessions() as session:
            row = await find_document(session, "lab", doc_id)
            # 实验屏障让前两个查询都拿到连接，避免用 sleep 猜调度顺序。
            await asyncio.wait_for(both.wait(), timeout=5)
            return row.title

    try:
        await migrate(engine)
        async with sessions() as session:
            try:
                await save_batch(session, "lab", ["A", "A"])
            except IntegrityError:
                print("同租户重名，整批回滚")
            else:
                raise AssertionError("同名冲突应当失败")
            ids = await save_batch(session, "lab", ["A", "B"])
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(read(i)) for i in (ids[0], ids[1], ids[0])]
        titles = [task.result() for task in tasks]
        print("读取", titles, "峰值", peak, "仍占用", active)
        assert titles == ["A", "B", "A"] and peak == 2 and active == 0
    finally:
        await engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        asyncio.run(exercise(Path(directory) / "batch.db"))
