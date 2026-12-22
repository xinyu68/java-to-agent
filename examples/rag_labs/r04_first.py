# region basic
import re

docs = {"A1": "R02 普通商品扣款后可延迟 15 分钟。",
        "A4": "R04 退款审核通过后三个工作日内原路退回。",
        "A6": "E10086 查询超时，状态未知。"}


def search(question):
    codes = set(re.findall(r"(?<![A-Za-z0-9_])(?:R[0-9]{2}|E[0-9]{5})(?![A-Za-z0-9_])", question))
    return [(k, v) for k, v in docs.items() if v.split()[0] in codes]


def build_context(rows):
    return [f"[{key}] {text}" for key, text in rows]


def ask(question, generate):
    context = build_context(search(question))
    if not context:
        return "资料不足"
    return generate(question, context)


def excerpt(question, context):
    return context[0]


if __name__ == "__main__":
    print(ask("R04 退款需要多久？", excerpt))
    print(ask("退的钱什么时候回来？", excerpt))
# endregion basic


# region sources
def ask_cited(question, generate):
    sources = [{"key": key, "quote": text} for key, text in search(question)]
    if not sources:
        return {"mode": "empty", "answer": "资料不足。", "sources": []}
    return generate(question, sources)
# endregion sources
