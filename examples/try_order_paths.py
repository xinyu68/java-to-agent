"""同一组只读工具，替换下一步的选择策略。全部使用合成数据。"""

from agent.domain import READS, choices, execute, verdict


# region trace
def inspect_order(order, minute, pick):
    facts, events = {}, []
    for _ in READS:
        allowed = choices(facts)
        if not allowed:
            break
        action = pick(tuple(allowed), dict(facts))
        if action not in allowed:
            return "blocked", events
        value = execute("alice", order, action)
        facts[action] = value
        events.append((action, value))
    return verdict(facts, minute), events


def payment_first(allowed, facts):
    return allowed[0]


def delivery_first(allowed, facts):
    return "query_delivery" if "query_delivery" in allowed else allowed[0]
# endregion trace


if __name__ == "__main__":
    for order, policy in [
        ("A17", payment_first), ("T30", payment_first),
        ("U50", payment_first), ("U50", delivery_first),
    ]:
        status, events = inspect_order(order, 16, policy)
        print(order, status, len(events))
        for name, value in events:
            print(" ", name, value)
