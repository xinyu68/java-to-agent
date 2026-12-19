"""已知两列的无边框规则表，坐标原点在整页左上角。"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Cell:
    bbox: tuple[float, float, float, float]
    text: str
    score: float

    @property
    def y(self):
        return (self.bbox[1] + self.bbox[3]) / 2


# 在合成 PDF 上运行 scan.read_scan，取包围框，分数保留四位小数。
REPLAY = [
    ((82, 50, 196, 86), "CODE", 0.9992),
    ((444, 51, 620, 84), "MINUTES", 0.9952),
    ((79, 159, 175, 196), "7101", 0.9998),
    ((441, 158, 492, 198), "15", 0.9999),
    ((79, 270, 178, 306), "7102", 0.9997),
    ((438, 267, 491, 309), "30", 0.9996),
]


# region restore
def restore(cells: list[Cell]) -> dict[str, Cell]:
    rows = []
    for cell in sorted(cells, key=lambda c: c.y):
        if not 0.95 <= cell.score <= 1:
            raise ValueError(f"低分或异常分数，请复核 {cell.bbox}")
        if not rows or cell.y - rows[-1][0].y > 20:
            rows.append([])
        rows[-1].append(cell)

    values = {}
    if len(rows) != 3:
        raise ValueError("本批次应有表头和两行规则")
    for i, row in enumerate(rows):
        if len(row) != 2:
            raise ValueError("缺列或多列")
        left, right = sorted(row, key=lambda c: c.bbox[0])
        if not left.bbox[2] < 400 < right.bbox[0]:
            raise ValueError("列位置异常")
        if i == 0:
            if (left.text, right.text) != ("CODE", "MINUTES"):
                raise ValueError("表头或单位改变")
            continue
        if not re.fullmatch("[0-9]{4}", left.text) or not re.fullmatch("[1-9][0-9]?", right.text):
            raise ValueError("规则编号或分钟数异常")
        if left.text in values:
            raise ValueError("重复规则")
        values[left.text] = right
    return values
# endregion restore
