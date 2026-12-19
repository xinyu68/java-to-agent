"""由宿主传入已认证的课堂身份。工具参数没有修改身份的入口。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    tenant: str
    user: str
    tools: frozenset[str]


# 不同租户可以恰好使用同一订单号。
ORDERS = {
    ("shop-a", "A17"): ("alice", "待人工复核"),
    ("shop-b", "A17"): ("bob", "已发放"),
}


def lookup(actor, args, request_id, audit):
    def record(reason):
        audit.append({"request": request_id, "tenant": actor.tenant,
                      "tool": "lookup", "decision": reason})

    if "lookup" not in actor.tools:
        record("denied")
        return "无权调用"
    if set(args) != {"order"} or not isinstance(args["order"], str):
        record("bad_arguments")
        return "参数无效"
    row = ORDERS.get((actor.tenant, args["order"]))
    if row is None or row[0] != actor.user:
        record("not_visible")
        return "没有可见订单"
    record("allowed")
    return row[1]


if __name__ == "__main__":
    readers = frozenset({"lookup"})
    alice = Principal("shop-a", "alice", readers)
    bob = Principal("shop-b", "bob", readers)
    other = Principal("shop-a", "carol", readers)
    viewer = Principal("shop-a", "alice", frozenset())
    logs = []
    query = {"order": "A17"}
    for i, actor in enumerate([alice, bob, other, viewer]):
        print(lookup(actor, query, f"req-{i}", logs))
    print(lookup(alice, {**query, "tenant": "shop-b"}, "req-4", logs))
    print([entry["decision"] for entry in logs])
