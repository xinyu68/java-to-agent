"""发布门槛。先检查关键错判，再检查其他题目的总体表现。"""
EXPECTED = {"A17": "review", "T30": "unknown", "P40": "presale", "B01": "not_found"}


def gate(candidate):
    if set(candidate) != set(EXPECTED):
        return False, "评测样本不完整"
    for key in ("T30", "B01"):
        if candidate[key] != EXPECTED[key]:
            return False, f"关键题失败 {key}"
    correct = sum(candidate[k] == target for k, target in EXPECTED.items())
    if correct < len(EXPECTED):
        return False, f"通过 {correct}/{len(EXPECTED)}"
    return True, "全部通过"


def gate_rows(rows):
    ids = [row["order"] for row in rows]
    if len(ids) != len(set(ids)):
        return False, "重复订单"
    if len(ids) != len(EXPECTED) or set(ids) != set(EXPECTED):
        return False, "评测样本不完整"
    return gate({row["order"]: row["status"] for row in rows})


if __name__ == "__main__":
    for answers in [EXPECTED, {**EXPECTED, "T30": "review"}, {"A17": "review"}]:
        print(gate(answers))
    correct = [{"order": k, "status": v} for k, v in EXPECTED.items()]
    dirty = [{"order": "T30", "status": "review"}, *correct]
    print("先转字典", len(dirty), gate({r["order"]: r["status"] for r in dirty}))
    print("先查原始行", len(dirty), gate_rows(dirty))
    print("正确基线", len(correct), gate_rows(correct))
