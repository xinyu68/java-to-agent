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


# region send
def send(transport, *, quota, remaining_ms, compatible=True):
    if quota < 1:
        return "本地额度不足"
    primary = transport("primary")
    decision = decide(primary, compatible=compatible, remaining_ms=remaining_ms)
    if decision != "切换到备用模型一次":
        return decision
    if quota < 2:
        return "无备用额度"
    backup = transport("backup")
    return "备用成功" if backup.status == 200 else "备用失败"
# endregion send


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
    for emitted, quota in [(False, 2), (True, 2), (False, 1), (False, 0)]:
        calls = []

        def call(name):
            calls.append(name)
            return Attempt(503, emitted=emitted) if name == "primary" else Attempt(200)

        print(send(call, quota=quota, remaining_ms=900), calls)
