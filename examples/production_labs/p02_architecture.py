"""应用服务只依赖调用约定。数据由不同的只读函数提供。"""
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

Delivery = Literal["empty", "timeout", "sent"]


@dataclass(frozen=True)
class Evidence:
    kind: Literal["普通", "预售"]
    delivery: Delivery


def decide(fact: Evidence, minute: int) -> str:
    if fact.delivery == "timeout":
        return "unknown"
    if fact.delivery == "sent":
        return "delivered"
    if fact.delivery != "empty":
        raise ValueError("未知发放状态")
    if fact.kind == "预售":
        return "presale"
    if fact.kind != "普通":
        raise ValueError("未知商品类型")
    return "review" if minute > 15 else "wait"


def investigate(order: str, minute: int, fetch: Callable[[str], Evidence]) -> str:
    return decide(fetch(order), minute)


if __name__ == "__main__":
    records = {
        "A17": Evidence("普通", "empty"),
        "T30": Evidence("普通", "timeout"),
        "P40": Evidence("预售", "empty"),
    }
    for order_id in records:
        print(order_id, investigate(order_id, 20, records.__getitem__))

    def slow_source(order: str) -> Evidence:
        return Evidence("普通", "timeout")

    print("切换来源", investigate("A17", 20, slow_source))
