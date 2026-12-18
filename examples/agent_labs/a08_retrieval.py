from rag.cases import DAY, DOCS
from rag.core import bm25, ordered, visible


def lookup(delivery, kind):
    if delivery != "empty":
        return "跳过检索"
    docs = visible(DOCS, "alice", DAY)
    ids = ordered(bm25(kind + "订单到账", docs), 3)
    required = "A2" if kind == "预售" else "A1"
    if required not in ids:
        return "证据不足"
    return next(c.text for c in docs if c.key == required)


print(lookup("timeout", "普通"))
print(lookup("empty", "普通"))
print(lookup("empty", "预售"))
