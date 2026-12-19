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


if __name__ == "__main__":
    baseline = Version("m1", "p1", "A1-A2", "tools1")
    candidate = replace(baseline, prompt="p2")
    expected = {"A17": "review", "T30": "unknown", "P40": "presale"}
    old = {**expected, "P40": "review"}
    new = {**expected, "T30": "review"}
    changes, lost, gained = compare(baseline, candidate, expected, old, new)
    print("变化", changes)
    print("退步", lost, "修复", gained)
