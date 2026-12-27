"""同一份归一化向量，供 Python 计算与 Java 检索交叉核验，默认只读。"""
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np

FILE = Path(__file__).parent / "hybrid/ai/src/test/resources/rules-512.json"
DOCS = ["A1 普通商品需检查付款后经过的分钟数", "A2 预售商品先查约定日期"]
QUERIES = [DOCS[1], "预售商品怎么查？", "预订的商品怎么查？", "发票怎么开？"]
CASES = [(0, False, []), (0, True, ["A2"]), (1, True, ["A2"]),
         (2, True, ["A2"]), (3, True, [])]


def encode():
    from rag.neural import Models

    model = Models()
    return {"documents": dict(zip(DOCS, model.encode(DOCS).tolist(), strict=True)),
            "questions": dict(zip(QUERIES, model.encode(QUERIES, query=True).tolist(), strict=True))}


# region lookup
def search(documents, query, can_read_presale):
    visible = ["A1", "A2"] if can_read_presale else ["A1"]
    scores = documents[:len(visible)] @ query
    i = int(scores.argmax())
    return [visible[i]] if scores[i] >= 0.65 else []
# endregion lookup


def check(source):
    documents = np.asarray([source["documents"][text] for text in DOCS], dtype=np.float32)
    questions = np.asarray([source["questions"][text] for text in QUERIES], dtype=np.float32)
    assert documents.shape == (2, 512) and questions.shape == (4, 512)
    for matrix in (documents, questions):
        np.testing.assert_allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-5)
    for index, allowed, expected in CASES:
        candidates = search(documents, questions[index], allowed)
        citations = candidates[:1]
        assert candidates == citations == expected
        print(index, allowed, "候选", candidates, "引用", citations)
    timings = []
    for i in range(120):
        begin = perf_counter_ns()
        search(documents, questions[1], True)
        if i >= 20:
            timings.append(perf_counter_ns() - begin)
    print("仅检索 中位微秒", round(median(timings) / 1000, 2))


if __name__ == "__main__":
    check(json.loads(FILE.read_text("utf8")))
