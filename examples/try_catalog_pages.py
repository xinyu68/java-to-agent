"""教学客户端的翻页与刷新策略。传入的 fetch 在单一身份下列举，不复用旧缓存。"""
import asyncio
from dataclasses import dataclass


@dataclass(frozen=True)
class Page:
    names: tuple[str, ...]
    cursor: str | None


# region refresh
class Directory:
    def __init__(self):
        self.version = 0
        self.names = None
        self.lock = asyncio.Lock()

    def changed(self):
        self.version += 1
        self.names = None

    async def refresh(self, fetch):
        async with self.lock:
            self.names = None
            for _ in range(3):
                version = self.version
                cursor, seen, draft = None, set(), []
                while True:
                    if cursor in seen or len(seen) >= 32:
                        raise ValueError("游标重复或页数超限")
                    seen.add(cursor)
                    page = await fetch(cursor)
                    if version != self.version:
                        break
                    draft.extend(page.names)
                    cursor = page.cursor
                    if cursor is None:
                        if len(set(draft)) != len(draft):
                            raise ValueError("工具名重复")
                        self.names = tuple(draft)
                        return self.names
            raise RuntimeError("目录连续变化，请稍后再试")
# endregion refresh


async def race(fail=False):
    view = Directory()
    called = []
    requested, release = asyncio.Event(), asyncio.Event()

    async def fetch(cursor):
        called.append(cursor)
        if cursor is None:
            return Page(("query_order",), "old" if view.version == 0 else "new")
        if cursor == "old":
            requested.set()
            await release.wait()
            return Page(("query_delivery",), None)
        if fail:
            raise TimeoutError("刷新失败")
        return Page(("query_receipt",), None)

    pending = asyncio.create_task(view.refresh(fetch))
    await requested.wait()
    view.changed()
    release.set()
    try:
        await pending
    except TimeoutError:
        pass
    return called, view.names


if __name__ == "__main__":
    for fail in (False, True):
        print(asyncio.run(race(fail)))
