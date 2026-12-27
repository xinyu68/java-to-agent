"""不依赖模型账号。输入是页面选择和脚本提议，返回值同时记录实际读取。"""

from agent_labs.a01_clarify import target


# region walk
def walk(visible, selected, proposals, read):
    order, reply = target(visible, selected)
    reads = []
    if order is None:
        return reply, reads

    status = None
    for action in proposals[:3]:
        if action == "payment":
            if reads:
                return "停止重复查询", reads
            reads.append(order)
            status = read(order)
        elif action == "answer":
            if status == "paid":
                return "已扣款", reads
            return "无法确认付款", reads
        else:
            return "动作未开放", reads
    return "提议用尽，尚无结论", reads
# endregion walk


# region show
def payment(order):
    return {"A17": "paid", "B01": "unknown"}[order]


if __name__ == "__main__":
    orders = ["A17", "B01"]
    normal = ["payment", "answer"]
    print(walk(orders, None, normal, payment))
    print(walk(orders, "A17", normal, payment))
    print(walk(orders, "B01", normal, payment))
    print(walk(orders, "A17", ["payment", "payment"], payment))
# endregion show
