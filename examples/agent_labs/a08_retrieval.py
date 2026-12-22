from rag.cases import CUT, DAY, DOCS
from rag.core import bm25, ordered, visible


def lookup(delivery, kind, *, owner="alice", day=DAY, source=DOCS):
    if delivery != "empty":
        return "跳过检索"
    required = {"普通": "A1", "预售": "A2"}.get(kind)
    if required is None:
        return "证据不足"
    docs = visible(source, owner, day)
    query = "预售例外" if kind == "预售" else "普通订单到账"
    ids = ordered(bm25(query, docs), 3) if docs else []
    if required not in ids:
        return "证据不足"
    hit = next(c for c in docs if c.key == required)
    return {"id": hit.key, "text": hit.body}


if __name__ == "__main__":
    print(lookup("timeout", "普通"))
    print(lookup("empty", "普通"))
    print(lookup("empty", "预售"))
    print(lookup("empty", "普通", day=CUT))
    print(lookup("empty", "普通", owner="bob"))
