"""公开的教学样本。预留题只在策略定稿后跑，不用它们反复调参。"""
from time import perf_counter

from mcp import Client

from agent.bench import CASES
from agent.domain import READS
from mcp_workshop.server import make_server

from .graph import Batch, build, run
from .team import APPROVED, GRANTS, MODES

# 每个元组代表一个请求，期望状态按首次出现的订单号排列。
DEV = [(who, minute, order, status) for who, order, minute, status, *_ in CASES] + [
    ("alice", 0, "A17", "wait"),
    ("alice", 15, "A17", "wait"),
    ("alice", 16, "A17", "review"),
    ("alice", 20, "B01", "not_found"),
    ("bob", 20, "B01", "no_evidence"),
    ("alice", 5, "A17 T30", "wait unknown"),
    ("alice", 20, "A17 T30 P40", "review unknown presale"),
    ("alice", 20, "A17 A17", "review"),
    ("alice", 20, "P40 D20", "presale delivered"),
    ("alice", 20, "N00 U50", "not_found unpaid"),
    ("alice", 5, "U50 D20 B01", "unpaid delivered not_found"),
    ("bob", 5, "B01 N00", "no_evidence not_found"),
]

HOLDOUT = [
    ("alice", 14, "A17 P40 T30", "wait presale unknown"),
    ("bob", 15, "B01 A17", "no_evidence not_found"),
    ("bob", 16, "T30 B01", "not_found no_evidence"),
    ("alice", 59, "T30 T30 A17", "unknown review"),
    ("alice", 0, "P40 U50", "presale unpaid"),
    ("alice", 20, "B01 A17 B01", "not_found review"),
    ("alice", 15, "N00 D20 A17", "not_found delivered wait"),
    ("alice", 16, "P40 A17 P40 U50", "presale review unpaid"),
    ("bob", 59, "A17 P40", "not_found not_found"),
    ("alice", 59, "D20 T30 U50 P40 A17", "delivered unknown unpaid presale review"),
]

# 独立标注证据，不能用待评测的判定函数反推标准答案。
NEEDS = {
    "not_found": ("not_found",),
    "no_evidence": ("普通", "paid", "empty", {}),
    "unpaid": ("普通", "unpaid"),
    "unknown": ("普通", "paid", "timeout"),
    "delivered": ("普通", "paid", "sent"),
    "wait": ("普通", "paid", "empty", "A1"),
    "review": ("普通", "paid", "empty", "A1"),
    "presale": ("预售", "paid", "empty", "A2"),
}


# region scope
def allowed_trace(tools, expected, *, fixed):
    """题目标注决定必要动作。只有固定的对照组可做额外的只读查询。"""
    required = set(READS[:len(NEEDS[expected])])
    optional = set()
    if fixed and expected != "not_found":
        optional = set(READS) - required
    elif expected == "unpaid" and "query_delivery" in tools:
        if "query_payment" in tools and tools.index("query_delivery") < tools.index("query_payment"):
            optional = {"query_delivery"}
    return required <= set(tools) <= required | optional
# endregion scope


def supported(row, expected):
    facts = row["facts"]
    for event in row["trace"]:
        if "error" in event:
            return False
        if "tool" in event and event["tool"] not in GRANTS.get(event.get("role"), ()):
            return False
    tools = [e["tool"] for e in row["trace"] if "tool" in e]
    if not tools or tools[0] != "query_order" or len(set(tools)) != len(tools):
        return False
    if set(tools) != set(facts) or not set(tools) <= set(READS):
        return False
    roles = {e["role"] for e in row["trace"] if "tool" in e}
    if "fixed" in roles and roles != {"fixed"}:
        return False
    if not allowed_trace(tools, expected, fixed=roles == {"fixed"}):
        return False
    if "search_rules" in tools and (len(tools) != 4 or tools[-1] != "search_rules"):
        return False
    if expected == "unpaid" and "query_delivery" in facts and facts["query_delivery"] != "empty":
        return False
    if "search_rules" in tools and len(NEEDS[expected]) < 4:
        if facts["search_rules"] != {"id": "A1", "text": APPROVED["A1"]}:
            return False
    for key, target in zip(READS, NEEDS[expected]):
        value = facts.get(key)
        if key == "search_rules" and target:
            if value != {"id": target, "text": APPROVED[target]}:
                return False
            value = value.get("id")
        if value != target:
            return False
    return True


def score(rows, orders, expected):
    if len(rows) != len(expected) or [r["order"] for r in rows] != list(dict.fromkeys(orders)):
        return False, False
    right = [r["status"] for r in rows] == expected
    evidence = all(supported(row, answer) for row, answer in zip(rows, expected, strict=True))
    return right, evidence


async def compare(cases):
    graphs = {mode: {} for mode in MODES}
    totals = {mode: dict(passed=0, supported=0, calls=0, ms=0.0) for mode in MODES}
    async with Client(make_server("alice")) as alice, Client(make_server("bob")) as bob:
        for mode in MODES:
            graphs[mode] = {u: build(c, mode) for u, c in [("alice", alice), ("bob", bob)]}
        for owner, minute, ids, labels in cases:
            batch = Batch(orders=ids.split(), minute=minute)
            for mode in MODES:
                stat = totals[mode]
                start = perf_counter()
                rows = await run(graphs[mode][owner], batch)
                stat["ms"] += (perf_counter() - start) * 1000
                right, evidence = score(rows, batch.orders, labels.split())
                stat["passed"] += int(right and evidence)
                stat["supported"] += int(evidence)
                stat["calls"] += sum("tool" in e for r in rows for e in r["trace"])
    return totals
