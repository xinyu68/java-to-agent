"""双问题拆解、冲突检测、引用与追问。全部在内存运行，只识别给定问法。"""

import re
from dataclasses import dataclass, replace
from datetime import date


@dataclass(frozen=True)
class Scope:
    tenant: str
    user: str
    session: str
    revision: int
    roles: frozenset[str]


@dataclass(frozen=True)
class Topic:
    scope: Scope
    product: str


@dataclass(frozen=True)
class Rule:
    key: str
    product: str
    field: str
    text: str
    role: str = "reader"
    tenant: str = "east"
    start: date = date(2026, 1, 1)
    end: date | None = None


# region inputs
TODAY = date(2026, 6, 1)
ALICE = Scope("east", "alice", "s1", 1, frozenset({"reader", "refund"}))
QUESTION = "普通商品，扣款后多久到账？退的钱多久能到？"
RULES = (
    Rule("A/v1/p2", "普通商品", "到账", "扣款后最多15分钟到账。"),
    Rule("B/v2/p4", "普通商品", "退款", "审核通过后3个工作日内退回。", "refund"),
    Rule("B/v1/p1", "普通商品", "退款", "审核通过后7个工作日内退回。", "refund",
         end=date(2026, 6, 1)),
    Rule("C/v1/p3", "普通商品", "退款", "审核通过后5个工作日内退回。", "refund"),
    Rule("D/v1/p1", "预售商品", "退款", "审核通过后2个工作日内退回。", "refund"),
    Rule("E/v1/p6", "普通商品", "退款", "审核通过后1个工作日内退回。", tenant="west"),
)
# endregion inputs


# region split
def split_question(raw):
    aliases = {
        "扣款后多久到账": "到账",
        "退的钱多久能到": "退款",
        "退款要多久": "退款",
        "那退款呢": "退款",
    }
    parts = raw.removesuffix("？").split("？")
    if not 1 <= len(parts) <= 2 or any(p not in aliases for p in parts):
        return []
    return list(dict.fromkeys(aliases[p] for p in parts))
# endregion split


# region history
def resolve(raw, scope, previous):
    explicit, sep, rest = raw.partition("，")
    if sep and explicit in {"普通商品", "预售商品"}:
        return Topic(scope, explicit), rest
    if raw == "那退款呢？" and previous and previous.scope == scope:
        return previous, raw
    return None, raw
# endregion history


# region evidence
def choose(rows, topic, field, at, budget):
    scope = topic.scope
    hits = [r for r in rows if r.tenant == scope.tenant and r.role in scope.roles
            and r.product == topic.product and r.field == field
            and r.start <= at and (r.end is None or at < r.end)]
    if not hits:
        return None, "资料不足"
    if len({r.text for r in hits}) > 1:
        return None, "条款不一致，请复核"
    rule = min(hits, key=lambda r: r.key)
    if len(f"[{rule.key}]{rule.text}") > budget:
        return None, "证据放不下"
    return rule, ""
# endregion evidence


# region cite
def verify(rule, key, quote, value, unit):
    if key != rule.key or quote != rule.text or type(value) is not int:
        return False
    if rule.field == "到账":
        return unit == "分钟" and quote == f"扣款后最多{value}分钟到账。"
    if rule.field == "退款":
        return unit == "工作日" and quote == f"审核通过后{value}个工作日内退回。"
    return False
# endregion cite


# region answer
def ask(raw, *, scope=ALICE, previous=None, rows=RULES, at=TODAY, budget=40):
    topic, question = resolve(raw, scope, previous)
    if not topic:
        return None, ["请确认商品类型"]
    fields = split_question(question)
    if not fields:
        return None, ["请确认具体问题"]
    rows = tuple(rows)  # 两个子查询共用同一快照，避免生成器在第一轮耗尽。
    lines = []
    for field in fields:
        rule, reason = choose(rows, topic, field, at, budget)
        prefix = f"{topic.product}·{field}"
        if rule is None:
            lines.append(f"{prefix} {reason}")
            continue
        # 本地摘录器模拟输出结构化提案，生产中还需检查模型响应格式。
        match = re.search(r"([0-9]{1,3})个?(分钟|工作日)", rule.text)
        if not match or not verify(rule, rule.key, rule.text, int(match[1]), match[2]):
            lines.append(f"{prefix} 引用未通过")
            continue
        lines.append(f"{prefix} {rule.text} [{rule.key}]")
    return topic, lines
# endregion answer


if __name__ == "__main__":
    state, result = ask(QUESTION)
    print(*result, sep="\n")
    state, result = ask("预售商品，退款要多久？", previous=state)
    print(*result)
    state, result = ask("那退款呢？", previous=state)
    print(*result)
    revoked = replace(ALICE, revision=2, roles=frozenset({"reader"}))
    print(*ask("那退款呢？", previous=state, scope=revoked)[1])
    print(*ask("普通商品，退款要多久？", scope=revoked)[1])
