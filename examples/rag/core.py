"""纯 Python 检索逻辑。先确定身份与时间范围，再对可见片段排名。"""
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date

import numpy as np


@dataclass(frozen=True)
class Chunk:
    key: str
    title: str
    body: str
    owner: str = "alice"
    since: date = date(2025, 1, 1)
    until: date | None = None

    @property
    def text(self):
        return self.title + "\n" + self.body


def visible(records, owner, day):
    return [c for c in records if c.owner == owner and c.since <= day
            and (c.until is None or day < c.until)]


def split(text, size=180, overlap=24):
    if not 0 <= overlap < size:
        raise ValueError("要求 0 <= overlap < size")
    for start in range(0, len(text), size - overlap):
        yield start, text[start:start + size]
        if start + size >= len(text):
            break


def terms(text):
    result = []
    for word in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*|[\u4e00-\u9fff]+", text.lower()):
        if word.isascii() or len(word) == 1:
            result.append(word)
        else:
            result.extend(word[i:i + 2] for i in range(len(word) - 1))
    return result


def bm25(query, records, k1=1.2, b=0.75):
    bags = {c.key: Counter(terms(c.text)) for c in records}
    df = Counter(term for bag in bags.values() for term in bag)
    n = len(bags)
    avg = sum(bag.total() for bag in bags.values()) / max(n, 1) or 1
    scores = defaultdict(float)
    for term in dict.fromkeys(terms(query)):
        idf = math.log1p((n - df[term] + 0.5) / (df[term] + 0.5))
        for key, bag in bags.items():
            if tf := bag[term]:
                norm = 1 - b + b * bag.total() / avg
                scores[key] += idf * tf * (k1 + 1) / (tf + k1 * norm)
    return dict(scores)


def ordered(scores, k):
    return sorted(scores, key=lambda key: (-scores[key], key))[:k]


def fuse(*rankings, constant=60):
    scores = defaultdict(float)
    for ranking in rankings:
        for pos, key in enumerate(dict.fromkeys(ranking), 1):
            scores[key] += 1 / (constant + pos)
    return dict(scores)


def retrieve(query, records, models=None, vectors=None, pool=6, pg=None):
    """records 必须已按当前用户和时间筛选。各路保留同一候选上限。"""
    lex = bm25(query, records)
    top = ordered(lex, pool)
    trace = {"bm25": {key: lex[key] for key in top}}
    if not records or models is None:
        return trace
    docs = {c.key: c for c in records}
    if vectors is None:
        vectors = models.encode([c.text for c in records])
    q = models.encode([query], query=True)[0]
    if pg is None:
        dense = dict(zip(docs, (np.asarray(vectors) @ q).tolist(), strict=True))
    else:
        dense = pg(q, pool)
    dense_top = ordered(dense, pool)
    trace["vector"] = {key: dense[key] for key in dense_top}
    mix = fuse(top, dense_top)
    candidates = ordered(mix, pool)
    trace["hybrid"] = {key: mix[key] for key in candidates}
    scores = models.rank(query, [docs[key].text for key in candidates])
    rerank = dict(zip(candidates, scores, strict=True))
    trace["rerank"] = {key: rerank[key] for key in ordered(rerank, pool)}
    return trace
