"""在 PyCharm 运行。输出可保存的 JSON 对照报告，不连接外部服务。"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from langgraph.checkpoint.sqlite import SqliteSaver

from agent.flow import build, config, initial
from reconcile import agent, ledger, scenarios
from reconcile.intake import Selection, inspect
from try_order_switch import entries, respond, switch, write_active

# region fixture
VERSION = "review-v2"
EXTRA = """order_id,side,tx_id,cents,occurred,visible
REC-024,account,TX-024,8000,10:00,10:00
REC-024,business,BZ-024-A,3000,10:01,10:01
REC-024,business,BZ-024-B,5000,10:02,10:02"""
# endregion fixture


def result_row(key, label, got, *, detail=None):
    return {"id": key, "expected": label, "observed": got, "ok": label == got,
            "detail": detail or {}}


def observations(row):
    return [row["status"], row["evidence"], row.get("rule", "")]


# region correction
def intake(db):
    start, first = inspect(db, Selection(), orders=("REC-019",), question="疑似双扣")
    assert first["status"] == "duplicate" and first["state"] == "WAITING_REVIEW"
    empty, clarify = inspect(db, start, question="另一笔，只查别提交")
    assert empty == Selection() and not clarify["tools"]
    different, last = inspect(db, empty, orders=("REC-022",), question="只查别提交")
    assert last["task_id"] != first["task_id"] and not last["note"]
    assert agent.detail(db, start.task)["state"] == "WAITING_REVIEW"
    assert not set(different.evidence) & set(start.evidence)
    return first, clarify, last
# endregion correction


def intake_checks(db):
    first, clarify, last = intake(db)
    rows = [result_row("I1", ["clarify", [], ""], observations(clarify)),
            result_row("I2", ["clarify", [], ""], observations(inspect(
                db, Selection(), orders=("REC-019", "REC-022"))[1])),
            result_row("C1", ["matched", ["TX-022", "BZ-022"], "R01-v1"],
                       observations(last), detail={"previous": first["evidence"]})]
    old = Selection("REC-019", first["task_id"], tuple(first["evidence"]))
    _, change = inspect(db, old, orders=("REC-017",))
    rows.append(result_row("C2", ["wait", ["TX-10086"], "R02-v1"], observations(change)))
    for i, code in enumerate(("REC-099", "REC-404"), 1):
        state, row = inspect(db, old, orders=(code,))
        assert state == Selection() and not row["tools"]
        rows.append(result_row(f"P{i}", ["not_found", [], ""], observations(row)))
    return rows


def business_checks(db):
    def wrong_receipt(*_):
        return [{"order_id": "REC-999"}]

    rows = []
    for i, params in enumerate((dict(fault="timeout"), dict(business=wrong_receipt)), 1):
        row = agent.investigate(db, "REC-018", **params)
        assert row["state"] == "WAITING_REVIEW" and row["facts"]["diff_cents"] is None
        rows.append(result_row(f"F{i}", ["unknown", ["TX-018"], "R05-v1"],
                               observations(row), detail={"trace": row["trace"]}))
    for i, status in enumerate(("wait", "missing"), 1):
        row = agent.investigate(db, "REC-020", at="10:12", day=f"2026-03-0{i}")
        rows.append(result_row(f"V{i}", [status, ["TX-020"], f"R02-v{i}"],
                               observations(row), detail={"trace": row["trace"]}))
    return rows


def approval_checks(path):
    # 这里切到订单工单示例，绝不拿对账工作台的复核模拟交易授权。
    rows = []
    with SqliteSaver.from_conn_string(path) as saver:
        graph = build(saver, path, writer=write_active)
        old = switch(path, 1, "A17")
        graph.invoke(initial(old, "alice", "A17", 20), config(old))
        for i, order in enumerate(("A18", "A17"), 1):
            switch(path, i + 1, order)
            verdict = respond(graph, path, old, "approve")
            rows.append(result_row(f"E{i}", ["expired", []], [verdict, entries(path)]))
    return rows


# region feedback
def feedback(db):
    ledger.import_csv(db, EXTRA)
    # 独立标注。前两笔解释错误，第三笔在确定判据后再公开。
    labels = {"REC-019": True, "REC-023": False, "REC-024": True}
    rows = []
    for order, expected in labels.items():
        facts = ledger.compare(order, "10:20", ledger.rows(db, order, "10:20"))
        legacy = facts["diff_cents"] != 0
        rows.append(result_row(order, expected, facts["review"],
                               detail={"legacy": legacy, "rollback": legacy,
                                       "status": facts["status"], "proof": facts["proof"]}))
    return rows
# endregion feedback


def score(rows, ids):
    if sorted(row["id"] for row in rows) != sorted(ids):
        raise ValueError("题目缺失、重复或多出")
    return {"passed": sum(row["ok"] for row in rows), "total": len(ids), "cases": rows}


def report():
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "ledger.db"
        ledger.seed(db)
        before = ledger.rows(db, None, "23:59")
        entry = score(intake_checks(db), "I1 I2 C1 C2 P1 P2".split())
        checks = score(business_checks(db), "F1 F2 V1 V2".split())
        expiry = score(approval_checks(str(Path(tmp) / "approvals.db")), ["E1", "E2"])
        assert before == ledger.rows(db, None, "23:59")
        assert not any(task["note"] for task in agent.tasks(db))
        change = score(feedback(db), ["REC-019", "REC-023", "REC-024"])
    return {
        "version": VERSION, "input": "DEMO_CSV + sample.csv (holdout only)",
        "boundaries": "demo-a / 2 reads + 1 rule + 1 optional visibility / no paid calls",
        "live": None, "cost": None, "intake": entry, "investigation": checks,
        "approval": expiry, "feedback": change,
        "routes": [item for split in ("dev", "holdout")
                   for item in scenarios.run(split, modes=("workflow", "timed", "agent"))],
    }


if __name__ == "__main__":
    data = report()
    print(json.dumps(data, ensure_ascii=False, indent=2))
    groups = [data[key] for key in ("intake", "investigation", "approval", "feedback")]
    assert all(row["passed"] == row["total"] for row in groups + data["routes"])
