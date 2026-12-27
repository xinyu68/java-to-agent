"""工具只能读取服务端绑定的订单。模型不能提供身份、时间或写操作。"""
from dataclasses import dataclass

from rag.cases import DAY, DOCS
from rag.core import bm25, ordered, visible

# 场景都以同一天 10:00 为起点，分钟数由模拟时钟给出。
ROWS = {
    "A17": ("alice", "普通", "paid", "empty"),
    "D20": ("alice", "普通", "paid", "sent"),
    "T30": ("alice", "普通", "paid", "timeout"),
    "P40": ("alice", "预售", "paid", "empty"),
    "U50": ("alice", "普通", "unpaid", "empty"),
    "X60": ("alice", "普通", "unknown", "empty"),
    "B01": ("bob", "普通", "paid", "empty"),
    "A18": ("alice", "普通", "paid", "empty"),
}
READS = ("query_order", "query_payment", "query_delivery", "search_rules")


def query_order(owner, order):
    row = ROWS.get(order)
    return row[1] if row and row[0] == owner else "not_found"


def search_rules(owner, kind):
    docs = visible(DOCS, owner, DAY)
    query = "预售例外" if kind == "预售" else "普通订单到账"
    hits = ordered(bm25(query, docs), 3)
    # 教学规则经业务审定。未配置的版本或租户不能沿用 A1 的时限。
    expected = "A2" if kind == "预售" else "A1"
    for doc in docs:
        if doc.key == expected and doc.key in hits:
            return {"id": doc.key, "text": doc.body}
    return {}


def execute(owner, order, tool):
    kind = query_order(owner, order)
    if tool == "query_order":
        return kind
    if kind == "not_found" or tool not in READS:
        raise PermissionError("不可访问")
    if tool == "search_rules":
        return search_rules(owner, kind)
    return ROWS[order][2 if tool == "query_payment" else 3]


def choices(facts):
    """依赖关系由代码约束。付款和发放可换序，证据充分时不再提供工具。"""
    if "query_order" not in facts:
        return ["query_order"]
    if facts["query_order"] == "not_found":
        return []
    if "query_payment" in facts and facts["query_payment"] != "paid":
        return []
    missing = [key for key in READS[1:3] if key not in facts]
    if missing:
        return missing
    if facts["query_delivery"] == "empty" and "search_rules" not in facts:
        return ["search_rules"]
    return []


def verdict(facts, minute):
    if choices(facts):
        return "incomplete"
    if facts["query_order"] == "not_found":
        return "not_found"
    if facts["query_payment"] == "unpaid":
        return "unpaid"
    if facts["query_payment"] != "paid":
        return "payment_unknown"
    match facts["query_delivery"]:
        case "timeout":
            return "unknown"
        case "sent":
            return "delivered"
        case "empty":
            rule = facts["search_rules"].get("id")
            if rule == "A2":
                return "presale"
            if rule == "A1":
                return "wait" if minute <= 15 else "review"
    return "no_evidence"


ANSWERS = {
    "running": "正在排查，请稍后查询。",
    "approved": "审批已通过，工单结果待核对，请勿重复批准。",
    "stale": "发放证据已变化或无法确认，旧审批失效，未建单。",
    "payment_unknown": "付款状态未知，核实前不能登记到账异常。",
    "not_found": "没有可见订单。",
    "unpaid": "尚未支付成功。",
    "delivered": "已查到发放记录。",
    "unknown": "发放查询超时，状态未知，保留请求编号稍后重查。",
    "presale": "预售商品，请核对约定发货日。",
    "no_evidence": "没有已核准的适用条款，不能判定超期。",
    "wait": "仍在宽限期内，建议 10:15 后复查。",
    "review": "已超过宽限期，未查到发放记录，等待人工确认。",
    "blocked": "动作不合法或达到上限，停止执行。",
    "cancelled": "已取消，未建单。",
    "rejected": "复核未通过，未建单。",
    "ticketed": "审批通过，已建立模拟工单。",
}


@dataclass
class Run:
    status: str
    facts: dict
    calls: list[str]


def baseline(owner, order, minute, *, dynamic=False):
    """固定路径先查两侧再查规则。动态路径用脚本策略模拟选工具。"""
    facts, calls = {}, []
    for fixed in READS:
        if dynamic:
            allowed = choices(facts)
            if not allowed:
                break
            name = allowed[0]
        else:
            name = fixed
        calls.append(name)
        facts[name] = execute(owner, order, name)
        if facts["query_order"] == "not_found" or facts.get("query_payment") == "unknown":
            break
    return Run(verdict(facts, minute), facts, calls)
