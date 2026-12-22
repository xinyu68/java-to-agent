def policy(facts):
    if "payment" not in facts:
        return "payment"
    if facts["payment"] != "paid":
        return "finish"
    if "delivery" not in facts:
        return "delivery"
    if facts["delivery"] == "empty" and "rule" not in facts:
        return "rule"
    return "finish"


def replay(delivery, limit, payment="paid"):
    tools = {"payment": payment, "delivery": delivery, "rule": "A1"}
    facts = {}
    for turn in range(1, limit + 1):
        action = policy(facts)
        if action == "finish":
            break
        facts[action] = tools[action]
        print(turn, action, facts[action])
    else:
        return "limit", facts
    return "finish", facts


if __name__ == "__main__":
    for value, rounds in [("timeout", 3), ("empty", 3), ("empty", 4)]:
        reason, seen = replay(value, rounds)
        print(reason, "读取", len(seen))
