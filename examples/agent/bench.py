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


def grade(run, case):
    _, _, _, expected, evidence, count = case
    required = set(READS[:count])
    toolset = set(run.calls)
    if expected != run.status or len(run.calls) != len(toolset):
        return False
    if not required <= toolset <= set(READS) or set(run.facts) != toolset:
        return False
    if expected == "not_found" and toolset != required:
        return False
    if evidence and run.facts.get("search_rules", {}).get("id") != evidence:
        return False
    return True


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
