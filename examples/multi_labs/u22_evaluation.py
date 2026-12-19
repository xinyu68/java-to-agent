"""全部订单的状态、必要证据和编号范围均正确，才算整题通过。"""
EXPECTED = {"A17": ("review", "A1"), "T30": ("unknown", "timeout")}


def grade(rows):
    if len(rows) != len(EXPECTED) or {r[0] for r in rows} != set(EXPECTED):
        return False, False
    right = all(status == EXPECTED[key][0] for key, status, proof in rows)
    supported = all(proof == EXPECTED[key][1] for key, status, proof in rows)
    return right, supported


if __name__ == "__main__":
    good = [("A17", "review", "A1"), ("T30", "unknown", "timeout")]
    samples = [good, good[::-1], [("A17", "review", "A2"), good[1]], good[:1]]
    for rows in samples:
        correct, complete = grade(rows)
        print("结论", correct, "依据", complete, "通过", correct and complete)
