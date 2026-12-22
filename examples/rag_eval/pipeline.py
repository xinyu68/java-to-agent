"""检索和答案函数只读查询与授权内容。评分函数才接触金标。"""
import re
from collections.abc import Callable
from statistics import mean

from rag.core import Chunk, bm25, ordered, visible

from .corpus import CASES, DAY, DOCS

Search = Callable[[str, list[Chunk], int], list[str]]


def lexical(query, records, k):
    return ordered(bm25(query, records), k)


# region rewrite
def expand(question, history):
    # 只接受本题集的单轮、单商品追问，线上需要校验会话归属和切换话题。
    query = history + " " + question if history and "它" in question else question
    if any(term in query for term in ("退的钱", "返款", "退回")):
        query += " 退款周期"
    return query
# endregion rewrite


def answer(question, history, candidates):
    """在合成条款上按字段抽取。不会调用生成模型。"""
    prompt = history + question
    code = re.search(r"\bE-\d+\b", prompt)
    if code:
        docs = [c for c in candidates if code.group() in c.body.split()]
        fields = ["处置"]
    else:
        docs = [c for c in candidates if c.title in prompt]
        fields = [f for f in ("到账时限", "取消期限", "单日限购", "延迟补偿",
                              "海外邮费", "内部结算", "首发折扣") if f in prompt]
        if any(term in prompt for term in ("退", "返款")):
            fields.append("退款周期")

    citations, facts = [], []
    if not fields:
        return [], [], "insufficient"
    for field in fields:
        matches = [c for c in docs if field in c.body]
        values = {re.split(r"：|\|", c.body)[-1].strip() for c in matches}
        if not values:
            return [], [], "insufficient"
        citations.extend(c.key for c in matches)
        if len(values) > 1:
            return [], citations, "conflict"
        facts.append(values.pop())
    return facts, citations, "answer"


# region predict
def predict(question, history, search: Search, rewrite, *, owner="alice", day=DAY):
    records = visible(DOCS, owner, day)
    allowed = {c.key: c for c in records}
    query = expand(question, history) if rewrite else question
    keys = list(search(query, records, 3))
    if len(keys) > 3 or len(set(keys)) != len(keys):
        raise ValueError("候选超限或重复，请检查检索器")
    if any(key not in allowed for key in keys):
        raise ValueError("检索器返回了不可见或未知片段，停止实验")
    docs = [allowed[k] for k in keys]
    facts, citations, decision = answer(question, history, docs)
    return dict(query=query, keys=keys, contexts=[c.text for c in docs],
                facts=facts, citations=citations, decision=decision)
# endregion predict


# region judge
def judge(case, result):
    gold, keys = set(case.gold), set(result["keys"])
    expected = "answer" if case.expected else ("conflict" if gold else "insufficient")
    return dict(
        recall=len(gold & keys) / len(gold) if gold else None,
        complete=gold <= keys if gold else None,
        evidence=set(result["citations"]) == gold if gold else None,
        correct=tuple(result["facts"]) == case.expected if case.expected else None,
        refusal=result["decision"] != "answer" if not case.expected else None,
        passed=(expected == result["decision"]
                and tuple(result["facts"]) == case.expected
                and set(result["citations"]) == gold),
    )
# endregion judge


def evaluate(search: Search = lexical, *, rewrite=False):
    rows = []
    for case in CASES:
        result = predict(case.question, case.history, search, rewrite)
        rows.append(dict(id=case.id, group=case.group, split=case.split,
                         question=case.question, history=case.history, **result,
                         gold=list(case.gold), expected=list(case.expected), **judge(case, result)))
    return rows


def summarize(rows):
    stats = {"n": len(rows)}
    for metric in ("recall", "complete", "evidence", "correct", "refusal", "passed"):
        values = [r[metric] for r in rows if r[metric] is not None]
        stats[metric] = round(mean(values), 4) if values else None
        stats[metric + "_n"] = len(values)
    return stats
