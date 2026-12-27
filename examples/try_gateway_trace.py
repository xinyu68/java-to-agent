"""串起请求、提供方尝试和费用。时间为教学时钟，计费为整数毫点。"""
import asyncio
from dataclasses import dataclass

from production_labs.p11_routing import Attempt, decide
from production_labs.p12_budget import charge


@dataclass(frozen=True)
class Reply:
    status: int | None
    delta: str
    elapsed: int
    usage: tuple[int, int] | None


BEFORE = Reply(503, "", 100, (12, 0))
OK = Reply(200, "查询完成", 300, (12, 4))
CUT = Reply(None, "查询", 200, None)
MISSING = Reply(200, "已核实", 300, None)


# region timeline
def timeline(task, primary, backup=OK):
    elapsed = 40  # 入口 10 毫秒，排队 30 毫秒
    rows = []
    for name, result in [("主", primary), ("备", backup)]:
        elapsed += result.elapsed
        fee = charge(*result.usage) if result.usage is not None else None
        rows.append((task, name, elapsed, fee))
        if result.status == 200:
            return rows, result.delta, "完成"
        if result.delta:
            return rows, result.delta, "中断"
        if decide(Attempt(result.status), remaining_ms=1500 - elapsed) != "切换到备用模型一次":
            break
    return rows, "", "失败"
# endregion timeline


def invoice(logs):
    total = pending = finished = 0
    for rows, _, status in logs:
        finished += int(status == "完成")
        for _, _, _, fee in rows:
            if fee is None:
                pending += 1
            else:
                total += fee
    unit = total / finished if finished and not pending else None
    return total, pending, finished, unit


# region retry
def attempts(requests, inner, outer):
    events = []
    for task in requests:
        for delivery in range(1, outer + 1):
            for call in range(1, inner + 1):
                events.append((task, delivery, call, 503))
    return events
# endregion retry


# region slow
async def backpressure():
    queue = asyncio.Queue(maxsize=1)
    taken, resume = asyncio.Event(), asyncio.Event()
    cancelled, marks = set(), []

    async def consume():
        for _ in range(2):
            task = await queue.get()
            try:
                if task in cancelled:
                    marks.append(task + "跳过")
                    continue
                marks.append(task + "执行")
                taken.set()
                await resume.wait()
                marks.append(task + "完成")
            finally:
                queue.task_done()

    worker = asyncio.create_task(consume())
    await queue.put("A")
    await taken.wait()
    queue.put_nowait("B")
    marks.append("B排队")
    try:
        queue.put_nowait("C")
    except asyncio.QueueFull:
        marks.append("C拒绝")
    cancelled.add("B")
    resume.set()
    await queue.join()
    await worker
    return marks
# endregion slow


def demo():
    logs = [timeline("T1", BEFORE), timeline("T2", CUT), timeline("T3", MISSING)]
    for item in logs:
        print(*item)
    print("账单", invoice(logs))
    for inner in (2, 1):
        print("尝试", attempts(["T4"], inner, 2))
    print(*asyncio.run(backpressure()))


if __name__ == "__main__":
    demo()
