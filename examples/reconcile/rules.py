"""合成规则小库。先裁剪可见范围，再切块、统计词频和检索。"""

import json
import math
import os
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date

DAY = "2026-03-01"
START = "2026-01-01"
CHANGE = "2026-03-02"
WINDOWS = (
    ("demo-a", 1, START, CHANGE, 15),
    ("demo-a", 2, CHANGE, None, 10),
    ("demo-b", 1, START, None, 30),
)
BASE = [
    ("R01-v1", "正常对齐", "账户与业务各一笔且金额一致，标记已对齐。多笔先查重复。"),
    ("R03-v1", "金额不一致", "双方各一笔且金额不符，列出整数分差额，交人工核查。"),
    (
        "R04-v1",
        "重复扣减或重复入账",
        "单侧出现多个不同流水号即转人工，即使总额一致。同号同内容重放只计一次。",
    ),
    ("R05-v1", "业务查询超时", "业务查询超时，状态未知。保留已知证据，转人工，不得推断为缺单。"),
    ("R06-v1", "仅有业务流水", "业务有记录但账户侧查空时，人工核对订单关联。"),
    ("R07-v1", "退款边界", "本练习不处理退款，负数流水需从普通对账批次中分开。"),
    ("R08-v1", "证据回放", "按首次可见时间回放，晚到的数据不能作为过去已知的证据。"),
]


def rule_for(status):
    return {
        "matched": "R01",
        "wait": "R02",
        "missing": "R02",
        "amount": "R03",
        "duplicate": "R04",
        "unknown": "R05",
        "business_only": "R06",
        "not_found": "",
    }[status]


def _day(day):
    if not isinstance(day, str) or not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        raise ValueError("日期格式应为 YYYY-MM-DD")
    date.fromisoformat(day)
    return day


def _within(day, start, end):
    return start <= day and (end is None or day < end)


def grace(tenant="demo-a", day=DAY):
    _day(day)
    for owner, _, start, end, mins in WINDOWS:
        if owner == tenant and _within(day, start, end):
            return mins
    raise ValueError("缺少适用的宽限期配置")


def _builtins(tenant):
    docs = [
        dict(id=key, tenant=tenant, title=title, text=text, start=START, end=None)
        for key, title, text in BASE
        if tenant in ("demo-a", "demo-b")
    ]
    for owner, version, start, end, mins in WINDOWS:
        if owner == tenant:
            docs.append(
                dict(
                    id=f"R02-v{version}",
                    tenant=owner,
                    title="业务延迟宽限期",
                    text=f"业务侧查询成功但无记录时，从扣减发生起等待 {mins} 分钟。到期仍为空，转人工复核。查询超时不适用。",
                    start=start,
                    end=end,
                )
            )
    return docs


TABLE = """
CREATE TABLE IF NOT EXISTS rec_rules (
    tenant TEXT NOT NULL, id TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL,
    start TEXT NOT NULL, end TEXT, PRIMARY KEY (tenant, id)
)
"""


def _extra(conn, tenant):
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute("SELECT * FROM rec_rules WHERE tenant=?", (tenant,))]


def catalog(tenant="demo-a", db=None):
    docs = _builtins(tenant)
    if db is not None:
        with closing(sqlite3.connect(db)) as conn:
            conn.execute(TABLE)
            docs += _extra(conn, tenant)
    return sorted(docs, key=lambda item: item["id"])


def put_rule(db, item, tenant="demo-a"):
    if not isinstance(item, dict) or item.keys() - {"id", "title", "text", "start", "end"}:
        raise ValueError("仅接受 id, title, text, start, end，由服务端确定租户")
    if not all(isinstance(item.get(key), str) for key in ("id", "title", "text", "start")):
        raise ValueError("id, title, text, start 都需要填写")
    key, title, body = item["id"], item["title"].strip(), item["text"].strip()
    if not re.fullmatch("R(09|[1-9][0-9])-v[1-9][0-9]*", key):
        raise ValueError("扩展规则格式为 R09-v1 至 R99-v1，可追加新版本")
    if not (1 <= len(title) <= 80 and 1 <= len(body) <= 2000):
        raise ValueError("标题 1 至 80 字，正文 1 至 2000 字")
    start = _day(item["start"])
    end = item.get("end") or None
    if end is not None and _day(end) <= start:
        raise ValueError("失效日须晚于生效日")
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute(TABLE)
        conn.execute("BEGIN IMMEDIATE")
        for old in _extra(conn, tenant):
            if old["id"] == key:
                raise ValueError("版本已存在")
            if (
                key[:3] == old["id"][:3]
                and (end is None or old["start"] < end)
                and (old["end"] is None or start < old["end"])
            ):
                raise ValueError("相同规则的版本有效期不得重叠")
        conn.execute(
            "INSERT INTO rec_rules VALUES(?,?,?,?,?,?)", (tenant, key, title, body, start, end)
        )
    return dict(tenant=tenant, id=key, title=title, text=body, start=start, end=end)


# region filter
def active(tenant="demo-a", day=DAY, db=None):
    _day(day)
    return [doc for doc in catalog(tenant, db) if _within(day, doc["start"], doc["end"])]


def by_code(code, tenant="demo-a", day=DAY, db=None):
    return next((r for r in active(tenant, day, db) if r["id"].split("-")[0] == code), None)


# endregion filter


# region chunks
def chunks(doc):
    text = doc["text"]
    for offset in range(0, len(text), 112):
        part = text[offset : offset + 128]
        yield f"{doc['id']}@{offset}", f"{doc['id']} {doc['title']} {part}"
        if offset + 128 >= len(text):
            break


CONCEPTS = (
    ("对齐", "对上", "一致"),
    ("宽限", "晚到", "等多久", "没到账", "延迟", "等待"),
    ("金额不", "数额不同", "差额", "钱不对"),
    ("重复", "两次", "多扣", "双扣"),
    ("超时", "卡住", "没响应", "无响应"),
    ("仅有业务", "账户侧查空", "没有扣款"),
    ("退款", "退钱"),
    ("回放", "可见", "历史"),
)


def encode(text):
    return [int(any(term in text for term in group)) for group in CONCEPTS]


# endregion chunks


def tokens(text):
    words = []
    for word in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower()):
        if word.isascii() or len(word) == 1:
            words.append(word)
        else:
            words.extend(word[i : i + 2] for i in range(len(word) - 1))
    return words


# region bm25
def lexical(query, parts):
    counts = {key: Counter(tokens(text)) for key, text in parts.items()}
    n = len(counts)
    avg = sum(doc.total() for doc in counts.values()) / n
    scores = defaultdict(float)
    for word in sorted(set(tokens(query))):
        df = sum(word in doc for doc in counts.values())
        weight = math.log(1 + (n - df + 0.5) / (df + 0.5))
        for key, doc in counts.items():
            freq = doc[word]
            if freq:
                norm = 1.2 * (0.25 + 0.75 * doc.total() / avg)
                scores[key] += weight * freq * 2.2 / (freq + norm)
    return scores


# endregion bm25


def _pg(dsn, vector, pool):
    import psycopg

    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute("CREATE TEMP TABLE rec_chunks (id text PRIMARY KEY, v vector) ON COMMIT DROP")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO rec_chunks VALUES(%s,%s::vector)",
                [(key, json.dumps(v)) for key, v in pool.items()],
            )
        rows = conn.execute(
            "SELECT id, 1 - (v <=> %s::vector) FROM rec_chunks", (json.dumps(vector),)
        )
        return {key: round(score, 6) for key, score in rows if score > 0}


def semantic(query, parts, dsn=None):
    v = encode(query)
    if not any(v):
        return {}
    pool = {key: vec for key, part in parts.items() if any(vec := encode(part))}
    if dsn:
        return _pg(dsn, v, pool)
    return {
        key: round(dot / (math.hypot(*v) * math.hypot(*vec)), 6)
        for key, vec in pool.items()
        if (dot := sum(a * b for a, b in zip(v, vec, strict=True)))
    }


def _rank(scores):
    return sorted(scores, key=lambda key: (-scores[key], key))


# region fusion
def fuse(*paths):
    scores = defaultdict(float)
    for path in paths:
        for rank, key in enumerate(_rank(path), start=1):
            scores[key] += 1 / (60 + rank)
    return scores


def rerank(query, scores, parts):
    codes = set(re.findall(r"R[0-9]{2}", query.upper()))
    return {
        key: value + int(key[:3] in codes) + 0.1 * int(query in parts[key])
        for key, value in scores.items()
    }


# endregion fusion


# region neural
def neural(query, parts, models, dsn=None):
    vector = models.encode([query], query=True)[0]
    matrix = models.encode(list(parts.values()))
    if dsn:
        pool = dict(zip(parts, matrix.tolist(), strict=True))
        return _pg(dsn, vector.tolist(), pool)
    return {
        key: round(float(score), 6)
        for key, score in zip(parts, matrix @ vector, strict=True)
        if score > 0
    }


def neural_rerank(query, scores, parts, models):
    keys = _rank(scores)[:20]
    return dict(zip(keys, models.rank(query, [parts[key] for key in keys]), strict=True))


# endregion neural


def search(query, tenant="demo-a", day=DAY, *, mode="rerank", k=3, db=None, models=None):
    if mode not in ("bm25", "vector", "hybrid", "rerank") or not 1 <= k <= 100:
        raise ValueError("选择 bm25 / vector / hybrid / rerank 和 1..100 条结果")
    docs = {doc["id"]: doc for doc in active(tenant, day, db)}
    query = query.strip()
    if not query or not docs:
        return [dict(r, score=0.0) for r in list(docs.values())[:k]]
    parts = dict(pair for doc in docs.values() for pair in chunks(doc))
    lex = lexical(query, parts) if mode != "vector" else {}
    vec = {}
    if mode != "bm25":
        dsn = os.getenv("RECONCILE_PG_DSN")
        vec = semantic(query, parts, dsn) if models is None else neural(query, parts, models, dsn)
    scores = lex if mode == "bm25" else vec if mode == "vector" else fuse(lex, vec)
    if mode == "rerank":
        scores = (
            rerank(query, scores, parts)
            if models is None
            else neural_rerank(query, scores, parts, models)
        )
    winners = {}
    for key in _rank(scores):
        code = key.split("@")[0]
        winners.setdefault(code, dict(docs[code], part=key, score=round(scores[key], 6)))
        if len(winners) == k:
            break
    return list(winners.values())


def verify_pg():
    """只在教学数据库显式配置 RECONCILE_PG_DSN 后运行。"""
    dsn = os.environ["RECONCILE_PG_DSN"]
    parts = dict(pair for doc in active() for pair in chunks(doc))
    for query in ("卡住", "钱不对", "双扣", "没到账"):
        local = semantic(query, parts)
        actual = semantic(query, parts, dsn)
        if not local or local != actual:
            raise AssertionError((query, local, actual))
    print("pgvector 与本地向量检索 4 题分数一致")
