from pathlib import Path
from tempfile import TemporaryDirectory

from langgraph.checkpoint.memory import InMemorySaver

from .domain import READS, Run, baseline
from .flow import build, config, initial

# 独立标注终态、必须证据和最少读取次数，review 只验收到人工中断。
CASES = [
    ("alice", "A17", 5, "wait", "A1", 4),
    ("alice", "A17", 20, "review", "A1", 4),
    ("alice", "D20", 5, "delivered", None, 3),
    ("alice", "T30", 20, "unknown", None, 3),
    ("alice", "P40", 20, "presale", "A2", 4),
    ("alice", "U50", 20, "unpaid", None, 2),
    ("alice", "N00", 5, "not_found", None, 1),
    ("bob", "A17", 5, "not_found", None, 1),
]


# 冻结八题的标准观察。不调用被测 execute 或 verdict 生成答案。
# 顺序对应订单、付款、发放、规则。标出的额外只读项供固定流程对比。
OBSERVATIONS = {
    ("alice", "A17"): ("普通", "paid", "empty", "A1"),
    ("alice", "D20"): ("普通", "paid", "sent", "A1"),
    ("alice", "T30"): ("普通", "paid", "timeout", "A1"),
    ("alice", "P40"): ("预售", "paid", "empty", "A2"),
    ("alice", "U50"): ("普通", "unpaid", "empty", "A1"),
    ("alice", "N00"): ("not_found",),
    ("bob", "A17"): ("not_found",),
}
TEXT = {
    "A1": "普通商品自扣款成功起允许延迟 15 分钟。超过宽限期仍未到账才登记异常。",
    "A2": "预售商品不适用普通商品的宽限期。请按商品页约定的发货日核对。",
}


def grade(run, case):
    owner, order, _, expected, evidence, count = case
    labels = dict(zip(READS, OBSERVATIONS[owner, order]))
    required = set(READS[:count])
    toolset = set(run.calls)
    if expected != run.status or len(run.calls) != len(toolset):
        return False
    if not required <= toolset <= set(labels) or set(run.facts) != toolset:
        return False
    if run.calls[0] != "query_order":
        return False
    if "search_rules" in toolset and run.calls.index("search_rules") != 3:
        return False
    if "search_rules" in labels:
        rule = labels["search_rules"]
        if evidence and rule != evidence:
            return False
        labels["search_rules"] = {"id": rule, "text": TEXT[rule]}
    return all(run.facts[name] == labels[name] for name in toolset)


def compare():
    with TemporaryDirectory() as temp:
        graph = build(InMemorySaver(), Path(temp) / "tickets.db")
        for number, case in enumerate(CASES):
            owner, order, minute = case[:3]
            task = str(number)
            output = graph.invoke(initial(task, owner, order, minute), config(task))
            tools = [e["name"] for e in output["events"] if e["kind"] == "tool"]
            runs = [baseline(owner, order, minute),
                    baseline(owner, order, minute, dynamic=True),
                    Run(output["status"], output["facts"], tools)]
            yield case, runs
