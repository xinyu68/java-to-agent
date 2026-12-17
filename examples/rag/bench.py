"""给每种排序保留原始候选，拒答题单列。"""
from .cases import CASES, DAY, DOCS
from .core import retrieve, visible


def report(models=None, pg=None):
    records = visible(DOCS, "alice", DAY)
    vectors = models.encode([c.text for c in records]) if models else None
    rows = []
    for question, gold in CASES:
        trace = retrieve(question, records, models, vectors, pg=pg)
        rows.append({"q": question, "gold": gold, "trace": trace})
    labeled = [r for r in rows if r["gold"]]
    measures = {}
    for name in rows[0]["trace"]:
        hits = complete = first = 0
        for row in labeled:
            keys = list(row["trace"][name])[:3]
            gold = set(row["gold"])
            hits += int(bool(gold.intersection(keys)))
            complete += int(gold.issubset(keys))
            first += int(bool(gold.intersection(keys[:1])))
        measures[name] = {"top1": first, "hit3": hits, "all3": complete, "n": len(labeled)}
    return {"docs": {c.key: c.text for c in records}, "rows": rows, "metrics": measures}
