docs = {"A1": "R02 普通商品扣款后可延迟 15 分钟。",
        "A4": "R04 退款审核通过后三个工作日内原路退回。",
        "A6": "E10086 查询超时，状态未知。"}


def search(question):
    return [(k, v) for k, v in docs.items() if v.split()[0] in question]


def build_context(rows):
    return [f"[{key}] {text}" for key, text in rows]


def ask(question, generate):
    context = build_context(search(question))
    if not context:
        return "资料不足"
    return generate(question, context)


def excerpt(question, context):
    return context[0]


print(ask("R04 退款需要多久？", excerpt))
print(ask("退的钱什么时候回来？", excerpt))
