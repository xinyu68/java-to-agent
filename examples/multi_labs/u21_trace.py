"""按任务和父子关系重建一段合成时间线。单位为毫秒。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    name: str
    parent: str
    start: int
    end: int
    result: str


def walk(spans, parent="", depth=0):
    for item in sorted(spans, key=lambda s: s.start):
        if item.parent != parent:
            continue
        print("  " * depth + item.name, item.end - item.start, item.result)
        walk(spans, item.name, depth + 1)


if __name__ == "__main__":
    spans = [
        Span("batch-7", "", 0, 130, "partial"),
        Span("A17", "batch-7", 5, 95, "review"),
        Span("T30", "batch-7", 5, 125, "unknown"),
        Span("rules", "A17", 65, 95, "A1"),
        Span("delivery", "T30", 25, 125, "timeout"),
    ]
    walk(spans)
    print("整批墙钟时间", spans[0].end - spans[0].start)
    print("两单分支耗时之和", sum(s.end - s.start for s in spans if s.parent == "batch-7"))
