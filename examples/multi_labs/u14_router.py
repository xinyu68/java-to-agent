"""离线分类器只识别几个课堂词。每次请求的订单号在入口单独绑定。"""
DOMAINS = {
    "payment": ("支付", "扣款"),
    "delivery": ("发放", "到账"),
    "policy": ("规则", "预售", "发货日"),
}
VISIBLE = {
    "A17": {"payment": "paid", "delivery": "empty", "policy": "A1"},
    "P40": {"payment": "paid", "delivery": "empty", "policy": "A2"},
}


def classify(question):
    return [name for name, words in DOMAINS.items() if any(w in question for w in words)]


def route(order, question, classifier=classify, *, selected=None, grants=None, trace=None):
    if order not in VISIBLE:
        return "not_found"
    proposed = classifier(question)
    if (not isinstance(proposed, list) or not proposed
            or any(not isinstance(name, str) or name not in DOMAINS for name in proposed)):
        return "clarify"
    targets = dict.fromkeys(proposed)
    # 课堂默认身份允许三个领域。显式的空集合表示一个领域都不允许。
    requested = set(DOMAINS) if selected is None else set(selected)
    authorized = set(DOMAINS) if grants is None else set(grants)
    if not targets.keys() <= (requested & authorized):
        return "denied"
    result = []
    for name in targets:
        if trace is not None:
            trace.append(name)
        result.append((name, VISIBLE[order][name]))
    return result


if __name__ == "__main__":
    print(route("P40", "支付扣款了吗？发放到哪一步了？"))
    print(route("P40", "预售商品按什么规则核对发货日？"))
    print(route("A17", "那个怎么样？"))
    print(route("B01", "支付成功了吗？"))
    print(route("A17", "发放了吗？", lambda _: ["delivery", "create_ticket"]))
    for proposal in (["payment", "policy"], ["policy"]):
        seen = []
        result = route("P40", "只解释预售规则", lambda _: proposal,
                       selected={"policy"}, grants={"policy"}, trace=seen)
        print(result, "实际读取", seen)
