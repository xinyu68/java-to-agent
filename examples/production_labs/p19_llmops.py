"""逐次对照同一批请求，一次仅改变一个版本。响应来自人工构造的样本。"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Version:
    model: str
    prompt: str
    rules: str
    tools: str


def compare(before, after, labels, old, new):
    changed = [key for key in vars(before) if getattr(before, key) != getattr(after, key)]
    if len(changed) != 1 or old.keys() != labels.keys() or new.keys() != labels.keys():
        raise ValueError("版本或样本不可直接比较")
    lost = [k for k in labels if old[k] == labels[k] and new[k] != labels[k]]
    gained = [k for k in labels if old[k] != labels[k] and new[k] == labels[k]]
    return changed, lost, gained


# region feedback
@dataclass(frozen=True)
class Feedback:
    case: str
    trace: str
    answer: str
    checked: str | None = None


def labels_for(records):
    cases = {}
    for row in records:
        if row.checked is None:
            continue
        if row.case in cases:
            raise ValueError("重复审核记录")
        cases[row.case] = row.checked
    return cases


def feedback(record):
    before = Version("m1", "p1", "A1-A2", "tools1")
    after = replace(before, prompt="p2")
    print("待核实", record.case, "已审样本", len(labels_for([record])))
    # 人工核对原始发放回执为 timeout 后给出的标签。原记录不覆盖。
    reviewed = replace(record, checked="unknown")
    labels = labels_for([reviewed])
    result = compare(before, after, labels, {record.case: record.answer}, {record.case: "review"})
    print("已审", labels, "退步", result[1], "修复", result[2])
    return result
# endregion feedback


if __name__ == "__main__":
    baseline = Version("m1", "p1", "A1-A2", "tools1")
    candidate = replace(baseline, prompt="p2")
    expected = {"A17": "review", "T30": "unknown", "P40": "presale"}
    old = {**expected, "P40": "review"}
    new = {**expected, "T30": "review"}
    changes, lost, gained = compare(baseline, candidate, expected, old, new)
    print("变化", changes)
    print("退步", lost, "修复", gained)
    feedback(Feedback("T30", "demo-trace", "unknown"))
