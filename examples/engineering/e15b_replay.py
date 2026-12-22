"""只重读一次超时输入。读取成功后再对每份文本独立解析和校验。"""

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass

from e11a_pipeline import Report, run_batch
from e15_quality import Record

from importer.parser import parse


# region result
@dataclass
class BatchResult:
    accepted: dict[int, Record]
    rejected: dict[int, str]
    first: Report
    retry: Report


# endregion result


# region pipeline
async def import_batch(
    ids: Iterable[int], read: Callable[[int], Awaitable[str]]
) -> BatchResult:
    first, retry = Report(), Report()
    await run_batch(ids, read, first, workers=2, capacity=2)
    if first.failed:
        await run_batch(sorted(first.failed), read, retry, workers=2, capacity=2)

    contents = first.success | retry.success
    accepted, rejected = {}, {}
    for key, text in sorted(contents.items()):
        try:
            title, body = parse(text)
            accepted[key] = Record(source=f"{key}.md", title=title, body=body)
        except ValueError as exc:
            rejected[key] = type(exc).__name__
    return BatchResult(accepted, rejected, first, retry)


# endregion pipeline


# region demo
async def demo():
    samples = {1: "# 甲\n文", 2: "# 乙", 3: "缺标题"}
    calls = Counter()

    async def read(key: int) -> str:
        calls[key] += 1
        await asyncio.sleep(0)
        if key == 2 and calls[key] == 1:
            raise TimeoutError
        return samples[key]

    result = await import_batch(samples, read)
    print("首轮超时", result.first.failed)
    print("通过", {k: doc.title for k, doc in result.accepted.items()})
    print("内容拒绝", result.rejected, "仍超时", result.retry.failed)
    print("读取次数", dict(sorted(calls.items())), "总数", calls.total())
    print("仍在读取", result.first.active, result.retry.active)


if __name__ == "__main__":
    asyncio.run(demo())
# endregion demo
