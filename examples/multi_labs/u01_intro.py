"""输入均为 Alice 已获准查看且已付款的合成订单。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Evidence:
    order: str
    delivery: str
    rule: str | None


def decide(item: Evidence, elapsed: int) -> str:
    if item.delivery == "sent":
        return "delivered"
    if item.delivery != "empty":
        return "unknown"
    if item.rule == "A2":
        return "presale"
    if item.rule == "A1":
        return "review" if elapsed > 15 else "wait"
    return "no_evidence"


if __name__ == "__main__":
    # 输入按调查完成顺序排列，最终报告按用户提问顺序展示。
    completed = [
        Evidence("P40", "empty", "A2"),
        Evidence("T30", "timeout", None),
        Evidence("A17", "empty", "A1"),
    ]
    by_order = {item.order: item for item in completed}
    for order in ("A17", "T30", "P40"):
        print(order, decide(by_order[order], 20))
