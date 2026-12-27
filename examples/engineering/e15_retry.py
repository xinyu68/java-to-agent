"""独立运行三个批次。只重读超时编号，内容拒绝不再读取。"""

import asyncio
from collections import Counter
from dataclasses import dataclass, field

from pydantic import BaseModel, Field


@dataclass
class Report:
    success: dict[int, str] = field(default_factory=dict)
    failed: dict[int, str] = field(default_factory=dict)
    active: int = 0


async def read_batch(ids, read):
    report = Report()
    queue = asyncio.Queue(maxsize=2)

    async def consume():
        while True:
            key = await queue.get()
            try:
                if key is None:
                    return
                report.active += 1
                try:
                    report.success[key] = await read(key)
                except TimeoutError:
                    report.failed[key] = "timeout"
                finally:
                    report.active -= 1
            finally:
                queue.task_done()

    async with asyncio.TaskGroup() as group:
        group.create_task(consume())
        group.create_task(consume())
        for key in ids:
            await queue.put(key)
        await queue.put(None)
        await queue.put(None)
        await queue.join()
    return report


class Record(BaseModel):
    source: str
    title: str = Field(min_length=1, max_length=80)
    body: str


def parse(text):
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


async def import_batch(ids, read):
    first = await read_batch(ids, read)
    retry = Report()
    if first.failed:
        retry = await read_batch(sorted(first.failed), read)

    contents = first.success | retry.success
    accepted = {}
    rejected = {}
    for key, text in sorted(contents.items()):
        try:
            title, body = parse(text)
            accepted[key] = Record(source=f"{key}.md", title=title, body=body)
        except ValueError as exc:
            rejected[key] = type(exc).__name__
    return first, retry, accepted, rejected


async def demo(scenario, always_timeout, third_text):
    samples = {1: "# 甲\n文", 2: "# 乙", 3: third_text}
    calls = Counter()

    async def read(key):
        calls[key] += 1
        await asyncio.sleep(0)
        if key == 2 and (always_timeout or calls[key] == 1):
            raise TimeoutError
        return samples[key]

    first, retry, accepted, rejected = await import_batch(samples, read)
    print(scenario, "首轮超时", first.failed)
    print("通过", {key: (doc.title, doc.body) for key, doc in accepted.items()})
    print("内容拒绝", rejected, "仍超时", retry.failed)
    print("读取次数", dict(sorted(calls.items())), "总数", calls.total())
    print("仍在读取", first.active, retry.active)


async def main():
    await demo("第二次恢复", False, "缺标题")
    await demo("持续超时", True, "缺标题")
    await demo("标题过长", False, "# " + "长" * 81)


if __name__ == "__main__":
    asyncio.run(main())
