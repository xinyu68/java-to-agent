"""两个独立的教学对照。不写工作台的同日流水，不执行真实退款。"""
# region time
import re
from datetime import datetime, timedelta


def instant(text):
    """与 Java 的日期版快照使用同一固定格式，只接收 UTC 整秒。"""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", text):
        raise ValueError("需要带日期的 UTC 时间")
    return datetime.fromisoformat(text)


def visibility(occurred, visible, at, grace=15):
    start, seen, now = instant(occurred), instant(visible), instant(at)
    if seen < start:
        raise ValueError("首次可见早于发生时间")
    return seen <= now, start + timedelta(minutes=grace)
# endregion time


# region refund
def settled_net(debit, refunds):
    """同一笔已确认扣减、同一快照中的退款事件，金额单位为分。"""
    if type(debit) is not int or debit <= 0:
        raise ValueError("需要正整数分")
    seen = {}
    total = 0
    for key, cents, state in refunds:
        if not isinstance(key, str) or not key.strip() or type(cents) is not int or cents <= 0:
            raise ValueError("无效退款事件")
        if state not in {"done", "pending", "failed"}:
            raise ValueError("未知退款状态")
        if key in seen:
            if seen[key] != (cents, state):
                raise ValueError("同一快照中的事件冲突")
            continue
        seen[key] = (cents, state)
        if state == "done":
            total += cents
    if total > debit:
        raise ValueError("累计退款超过扣减")
    return debit - total
# endregion refund


if __name__ == "__main__":
    for at in ("2026-03-02T00:01:00Z", "2026-03-02T00:02:00Z"):
        found, deadline = visibility("2026-03-01T23:59:00Z", "2026-03-02T00:02:00Z", at)
        print(at, found, deadline.isoformat())
    rows = [("A", 2000, "done"), ("A", 2000, "done"), ("B", 500, "pending")]
    print("净额", settled_net(10000, rows))
    try:
        settled_net(10000, rows + [("A", 2500, "done")])
    except ValueError as exc:
        print(exc)
