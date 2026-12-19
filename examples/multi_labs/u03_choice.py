"""以同一批订单比较实际查了哪些字段。只读内存，不估算模型性能。"""
# (支付状态, 发放状态, 适用规则)，假定均已完成订单鉴权。
ROWS = {
    "A17": ("paid", "empty", "A1"),
    "T30": ("paid", "timeout", "A1"),
    "U50": ("unpaid", "empty", "A1"),
}
EXPECTED = {"A17": "review", "T30": "unknown", "U50": "unpaid"}


def investigate(order: str, *, eager: bool):
    row = ROWS[order]
    calls = []

    def read(name: str, index: int):
        calls.append(name)
        return row[index]

    payment = read("payment", 0)
    delivery = read("delivery", 1) if eager or payment == "paid" else None
    need_rule = payment == "paid" and delivery == "empty"
    rule = read("rule", 2) if eager or need_rule else None

    if payment == "unpaid":
        status = "unpaid"
    elif delivery == "timeout":
        status = "unknown"
    elif delivery == "sent":
        status = "delivered"
    elif need_rule and rule == "A1":  # 固定在扣款 20 分钟时
        status = "review"
    else:
        status = "no_evidence"
    return status, calls


if __name__ == "__main__":
    for eager in (True, False):
        runs = [investigate(order, eager=eager) for order in EXPECTED]
        correct = sum(status == label for (status, _), label in zip(runs, EXPECTED.values()))
        counts = [len(calls) for _, calls in runs]
        print("全查" if eager else "按需", correct, "/", len(runs), counts, sum(counts))
