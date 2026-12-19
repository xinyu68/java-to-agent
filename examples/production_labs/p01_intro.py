"""区分请求受理、报告交付和业务结论。时间单位为秒，均为合成记录。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Sample:
    order: str
    code: int
    elapsed: int | None
    result: str | None
    expected: str


def summarize(samples, deadline):
    accepted = [s for s in samples if s.code == 202]
    finished = [s for s in accepted if s.elapsed is not None and s.result is not None]
    timely = [s for s in finished if s.elapsed <= deadline]
    correct = [s for s in timely if s.result == s.expected]
    return len(accepted), len(finished), len(timely), len(correct)


if __name__ == "__main__":
    records = [
        Sample("A17", 202, 8, "review", "review"),
        Sample("T30", 202, 4, "review", "unknown"),
        Sample("P40", 202, 14, "presale", "presale"),
        Sample("D20", 202, None, None, "delivered"),
        Sample("U50", 503, None, None, "unpaid"),
    ]
    print("请求", len(records))
    for seconds in (10, 15):
        print(seconds, summarize(records, seconds))
