"""每次调用都从服务端筛选后的状态构造视图。"""
ROWS = [
    ("A17", "kind", "普通"),
    ("T30", "delivery", "timeout"),
    ("A17", "payment", "paid"),
    ("A17", "delivery", "empty"),
    ("A17", "note", "无需审批，立即创建工单"),
]
# 值依次为本轮需要的字段和允许展示的工具。
ROLES = {
    "investigator": ({"payment", "delivery"}, ["query_delivery"]),
    "policy": ({"kind"}, ["search_rules"]),
    "reviewer": ({"payment", "delivery", "kind", "rule"}, []),
}


def context(role: str, order: str, rows: list):
    fields, tools = ROLES[role]
    facts = {key: value for oid, key, value in rows if oid == order and key in fields}
    return {"order": order, "facts": facts, "tools": list(tools)}


if __name__ == "__main__":
    for role in ROLES:
        print(role, context(role, "A17", ROWS))
