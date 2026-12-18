from agent.domain import baseline


def broken(result):
    # 故意写错，用来复现一次误报。
    rows = [] if result in ("empty", "timeout") else ["sent"]
    return "review" if not rows else "delivered"


for order in ("A17", "T30"):
    result = baseline("alice", order, 20, dynamic=True)
    raw = result.facts["query_delivery"]
    print(order, raw, "旧", broken(raw), "修复后", result.status)
    print("轨迹", result.calls)
