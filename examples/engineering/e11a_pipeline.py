"""有界并发读取。每个编号在输入中只出现一次，单次调用使用独立统计对象。"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field


# region batch
@dataclass
class Report:
    success: dict[int, str] = field(default_factory=dict)
    failed: dict[int, str] = field(default_factory=dict)
    active: int = 0
    peak_active: int = 0
    peak_waiting: int = 0
    blocked: int = 0


async def run_batch(
    ids: Iterable[int],
    read: Callable[[int], Awaitable[str]],
    report: Report,
    *,
    workers: int = 2,
    capacity: int = 2,
) -> None:
    if workers < 1 or capacity < 1:
        raise ValueError("并发数与容量都要大于零")
    queue: asyncio.Queue[int | None] = asyncio.Queue(maxsize=capacity)

    async def consume() -> None:
        while True:
            doc_id = await queue.get()
            try:
                if doc_id is None:
                    return
                report.active += 1
                report.peak_active = max(report.peak_active, report.active)
                try:
                    report.success[doc_id] = await read(doc_id)
                except TimeoutError:
                    report.failed[doc_id] = "timeout"
                finally:
                    report.active -= 1
            finally:
                queue.task_done()

    async with asyncio.TaskGroup() as group:
        for _ in range(workers):
            group.create_task(consume())
        for doc_id in ids:
            if queue.full():
                report.blocked += 1
            await queue.put(doc_id)
            report.peak_waiting = max(report.peak_waiting, queue.qsize())
        for _ in range(workers):
            await queue.put(None)
        await queue.join()


# endregion batch


# region replay
async def demo() -> None:
    attempts: list[int] = []

    async def read(doc_id: int) -> str:
        attempts.append(doc_id)
        await asyncio.sleep(0)
        if doc_id == 3 and attempts.count(3) == 1:
            raise TimeoutError
        return f"文档-{doc_id}"

    first = Report()
    await run_batch(range(1, 7), read, first)
    print("峰值", first.peak_active, first.peak_waiting, "发生背压", first.blocked > 0)
    print("首轮", sorted(first.success), first.failed)
    retry = Report()
    await run_batch(sorted(first.failed), read, retry)
    print("重放", retry.success, "总调用", len(attempts))


# endregion replay


# region cancel
async def cancel_demo() -> None:
    started = asyncio.Event()

    async def hold(doc_id: int) -> str:
        started.set()
        await asyncio.Event().wait()  # 等待外部取消
        return str(doc_id)

    report = Report()
    job = asyncio.create_task(run_batch(range(100), hold, report))
    await started.wait()
    job.cancel()
    try:
        await job
    except asyncio.CancelledError:
        print("已取消，仍在处理", report.active, "已完成", len(report.success))


# endregion cancel


async def main() -> None:
    await demo()
    await cancel_demo()


if __name__ == "__main__":
    asyncio.run(main())
