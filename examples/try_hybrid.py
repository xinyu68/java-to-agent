"""右键运行。实时计算分词和 BM25，复用网页第三题冻结的向量顺序与重排分数。"""
from unicodedata import normalize

from rag.cases import CASES, DAY, DOCS
from rag.core import bm25, fuse, ordered, terms, visible


# region code
def normalize_code(code):
    text = normalize("NFKC", code).strip().lower()
    tokens = terms(text)
    if tokens != [text] or not text.isascii():
        raise ValueError("编号必须是一个完整词项")
    return text
# endregion code


# region explain
def explain(records, key, query):
    unique = dict.fromkeys(terms(query))
    result = {}
    for word in unique:
        df = sum(word in terms(doc.text) for doc in records)
        part = bm25(word, records).get(key, 0.0)
        result[word] = (df, round(part, 4))
    return result, round(bm25(query, records).get(key, 0.0), 4)
# endregion explain


# region window
def window(lexical, dense, depth, constant=60):
    if depth < 1 or constant < 1:
        raise ValueError("窗口和排名常数都必须为正")
    scores = fuse(lexical[:depth], dense[:depth], constant=constant)
    return ordered(scores, len(scores))
# endregion window


# region replay
def replay(width):
    if not 1 <= width <= 6:
        raise ValueError("重排预算应在 1 到 6 之间")
    question, gold = CASES[2]
    records = visible(DOCS, "alice", DAY)
    lexical = ordered(bm25(question, records), 6)
    dense = ["A1", "A3", "A5", "A4", "A9", "A6"]
    logits = {"A1": 2.6865, "A3": -2.6417, "A5": -3.4176,
              "A4": -3.9050, "A9": -5.6319, "A6": -8.8268}
    pool = window(lexical, dense, 6)[:width]
    scores = {key: logits[key] for key in pool}
    top = ordered(scores, 1)[0]
    return pool, top, top in gold
# endregion replay


if __name__ == "__main__":
    print("规范化", normalize_code(" Ｒ０２－ｖ１ "))
    allowed = visible(DOCS, "alice", DAY)
    for key in ("A6", "A10"):
        print(key, *explain(allowed, key, "E10086 查询"))
    for depth in (1, 2):
        print("每路窗口", depth, window(["A6"], ["A10", "A6", "A8"], depth))
    for width in (1, 2, 6):
        print("重排预算", width, *replay(width))
