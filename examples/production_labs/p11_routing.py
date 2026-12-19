"""基于已经发生的事实做一次路由决策。没有自动重放外部操作。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Attempt:
    status: int | None
    emitted: bool = False
    writable_action: bool = False


def decide(attempt, *, compatible=True, remaining_ms=1500, needed_ms=800):
    if attempt.status == 200:
        return "采用主模型"
    if attempt.emitted:
        return "保留已发内容，标记中断"
    if attempt.writable_action:
        return "先核实写入结果"
    if attempt.status not in {429, 503}:
        return "停止，检查错误分类"
    if not compatible:
        return "备用模型不满足要求"
    if remaining_ms < needed_ms:
        return "剩余时间不足"
    return "切换到备用模型一次"


if __name__ == "__main__":
    inputs = [
        (Attempt(200), {}),
        (Attempt(429), {}),
        (Attempt(503), {"compatible": False}),
        (Attempt(None, emitted=True), {}),
        (Attempt(401), {}),
        (Attempt(503, writable_action=True), {}),
        (Attempt(429), {"remaining_ms": 500}),
    ]
    for result, settings in inputs:
        print(result.status or "断流", decide(result, **settings))
