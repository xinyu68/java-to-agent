"""只处理已确认可见且已扣款的样本。固定在 10:20，补查用脚本模拟。"""
ROWS = {
    "A17": ("普通", "empty"),
    "P40": ("预售", "empty"),
    "T30": ("普通", "timeout"),
}
RULES = {"普通": "A1", "预售": "A2"}


def next_step(facts, attempts):
    if "delivery" not in facts:
        return "delivery"
    if facts["delivery"] == "timeout":
        return "delivery" if attempts < 2 else "unknown"
    if facts["delivery"] == "sent":
        return "delivered"
    if facts["delivery"] != "empty":
        return "unknown"
    if "rule" not in facts:
        return "rule"
    return {"A1": "review", "A2": "presale"}.get(facts["rule"], "no_evidence")


def investigate(order, budget=3):
    kind, status = ROWS[order]
    facts, trace = {}, []
    attempts = 0
    while True:
        action = next_step(facts, attempts)
        if action not in {"delivery", "rule"}:
            return trace, action
        if len(trace) >= budget:
            return trace, "budget_exhausted"
        if action == "delivery":
            attempts += 1
            facts[action] = status
        else:
            facts[action] = RULES.get(kind)
        trace.append((action, facts[action]))


if __name__ == "__main__":
    for key in ROWS:
        print(key, *investigate(key))
    print("A17", *investigate("A17", budget=1))
