"""这些数字是教学预算，单位为模拟 token。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Block:
    label: str
    cost: int


FIXED = 300   # 本轮指令和问题
OUTPUT = 320  # 给生成预留的空间
TOOL = Block("工具原文", 700)
FACT = Block("工具摘要", 130)
PAST = Block("历史原文", 500)
BRIEF = Block("历史摘要", 120)


def fit(window: int):
    # 一个工具调用及其全部回复作为一个整体。摘要用独立事实块代替整组。
    for tool, history in ((TOOL, PAST), (TOOL, BRIEF), (TOOL, None), (FACT, None)):
        blocks = [tool] if history is None else [tool, history]
        total = FIXED + OUTPUT + sum(block.cost for block in blocks)
        if total <= window:
            return [block.label for block in blocks], total
    raise ValueError("关键信息放不下")


if __name__ == "__main__":
    for size in (1900, 1500, 1400, 800, 700):
        try:
            labels, used = fit(size)
            print(size, *labels, used)
        except ValueError as error:
            print(size, error)
