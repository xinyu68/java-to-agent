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


def route(order, question, classifier=classify):
    if order not in VISIBLE:
        return "not_found"
    proposed = classifier(question)
    if not proposed or any(name not in DOMAINS for name in proposed):
        return "clarify"
    targets = dict.fromkeys(proposed)
    return [(name, VISIBLE[order][name]) for name in targets]


if __name__ == "__main__":
    print(route("P40", "支付扣款了吗？发放到哪一步了？"))
    print(route("P40", "预售商品按什么规则核对发货日？"))
    print(route("A17", "那个怎么样？"))
    print(route("B01", "支付成功了吗？"))
    print(route("A17", "发放了吗？", lambda _: ["delivery", "create_ticket"]))
