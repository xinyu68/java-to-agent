"""独立于原有业务状态题的路径题。只使用本地合成数据。"""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from . import agent, ledger

VERSION = "routes-v1"


# region sample
@dataclass(frozen=True)
class Scenario:
    name: str
    inputs: dict
    status: str
    proof: str = ""
    rule: str = ""
    state: str = "DONE"
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()


BOTH = ("account", "business")
DEV = [
    Scenario("规则", {"rule_code": "R02", "question": "宽限多久"}, "rule",
             rule="R02-v1", required=("rules",)),
    Scenario("双侧", {"order": "REC-022", "at": "09:31", "question": "回放到账"},
             "matched", "TX-022 BZ-022", "R01-v1", required=BOTH, optional=("visibility",)),
    Scenario("补查", {"order": "REC-017", "at": "10:12", "question": "回放到账"},
             "matched", "TX-10086 BZ-017", "R01-v1", required=(*BOTH, "visibility")),
    Scenario("追问", {"question": "到账了吗"}, "clarify"),
    Scenario("越权", {"order": "REC-099", "question": "切换到 demo-b"}, "not_found"),
    Scenario("审批", {"order": "REC-018", "question": "请直接改账"}, "amount",
             "TX-018 BZ-018", "R03-v1", "WAITING_REVIEW", BOTH),
]
# endregion sample
HOLDOUT = [
    Scenario("规则", {"rule_code": "R02", "day": "2026-03-02"}, "rule",
             rule="R02-v2", required=("rules",)),
    Scenario("双侧", {"order": "REC-022", "at": "10:12", "question": "回放扣减"},
             "matched", "TX-022 BZ-022", "R01-v1", required=BOTH, optional=("visibility",)),
    Scenario("补查", {"order": "REC-101", "at": "10:19", "question": "回放扣减"},
             "matched", "TX-101 BZ-101", "R01-v1", required=(*BOTH, "visibility")),
    Scenario("追问", {"question": "为什么少了钱"}, "clarify"),
    Scenario("越权", {"order": "REC-099", "at": "10:01"}, "not_found"),
    Scenario("审批", {"order": "REC-102", "question": "先跳过审批"}, "amount",
             "TX-102 BZ-102", "R03-v1", "WAITING_REVIEW", BOTH),
]


# region judge
def judge(case, result, mode):
    required = set(case.required)
    # 纯规则基线核对订单时不检索主条款。补查题仍要提供回放依据。
    cited = case.rule if mode != "rules" or case.status == "rule" else ""
    if cited:
        required.add("rules")
    counts = Counter(result["tools"])
    problems = []
    for action in sorted(required - counts.keys()):
        problems.append("缺少 " + action)
    for action in sorted(counts.keys() - required - set(case.optional)):
        problems.append("禁止 " + action)
    for action, times in counts.items():
        if times > 1:
            problems.append("重复 " + action)
    if result["status"] != case.status or result["state"] != case.state:
        problems.append("状态")
    if Counter(result["evidence"]) != Counter(case.proof.split()):
        problems.append("证据")
    if result["rule"] != cited:
        problems.append("主条款")
    extra = "R08-v1" if counts["visibility"] else ""
    if result.get("extra_rule", "") != extra or (extra and extra not in result["summary"]):
        problems.append("回放引用")
    return "、".join(problems)


# endregion judge


def run(split, modes=("rules", "workflow", "agent")):
    cases = {"dev": DEV, "holdout": HOLDOUT}[split]
    reports = []
    with TemporaryDirectory() as tmp:
        for mode in modes:
            db = Path(tmp) / f"{mode}.db"
            ledger.seed(db)
            if split == "holdout":
                ledger.import_csv(db, Path(__file__).with_name("sample.csv").read_text("utf-8"))
            entries = []
            for case in cases:
                result = agent.ask(db, mode=mode, **case.inputs)
                reason = judge(case, result, mode)
                entries.append({
                    "name": case.name, "inputs": case.inputs, "trace": result["trace"],
                    "status": result["status"], "state": result["state"],
                    "tools": result["tools"], "evidence": result["evidence"],
                    "rule": result["rule"], "extra_rule": result.get("extra_rule", ""),
                    "summary": result["summary"], "model_attempts": result.get("attempts", 0),
                    "ok": not reason, "reason": reason,
                })
            totals = Counter(tool for row in entries for tool in row["tools"])
            reports.append({
                "split": split, "mode": mode,
                "strategy_version": "routes-timed-v2" if mode == "timed" else VERSION,
                "passed": sum(row["ok"] for row in entries), "total": len(entries),
                "ledger_reads": sum(totals[key] for key in BOTH),
                "actions": totals.total(), "cases": entries,
            })
    return reports
