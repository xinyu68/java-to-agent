from dataclasses import dataclass


@dataclass(frozen=True)
class Record:
    number: int
    version: str
    answer: str
    leaked: bool = False
    corpus: str = "docs-1"


def grade(expected, records, version, corpus="docs-1"):
    scores = dict.fromkeys(expected, "缺失")
    for row in records:
        if row.version != version or row.corpus != corpus or row.number not in expected:
            raise ValueError("批次或题号不匹配")
        if scores[row.number] != "缺失":
            raise ValueError("重复题号")
        if row.leaked:
            status = "越权"
        elif row.answer == "超时":
            status = "超时"
        else:
            status = "通过" if row.answer == expected[row.number] else "答错"
        scores[row.number] = status
    return scores


def diff(old, new):
    if old.keys() != new.keys():
        raise ValueError("题目集合不同")
    gained = [i for i in old if old[i] != "通过" and new[i] == "通过"]
    lost = [i for i in old if old[i] == "通过" and new[i] != "通过"]
    blockers = [i for i in new if new[i] == "越权"]
    return gained, lost, blockers


if __name__ == "__main__":
    cases = {1: "拒绝", 2: "上限70"}
    a = grade(cases, [Record(1, "A", "拒绝"), Record(2, "A", "上限50")], "A")
    b = grade(cases, [Record(2, "B", "上限70"), Record(1, "B", "拒绝", leaked=True)], "B")
    print(a, b)
    gains, regressions, blocked = diff(a, b)
    print("新增通过", gains, "退化", regressions, "禁止发布" if blocked else "继续评审")
