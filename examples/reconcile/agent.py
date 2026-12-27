"""本地调查图。每次调查产生唯一任务，复核沿原线程恢复，报告与意见分开展示。"""

import json
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import TypedDict
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import ledger, rules
from .gateway import Gateway, render


# region state
class Case(TypedDict, total=False):
    order: str
    at: str
    tenant: str
    day: str
    question: str
    mode: str
    fault: str
    observations: dict
    chosen: str
    facts: dict
    clause: dict
    extra_rule: dict
    summary: str
    action: str
    tools: list[str]
    note: str


# endregion state


# region route
def route(s, gateway):
    if "facts" in s:
        if s["facts"]["status"] != "matched" or "回放" not in s["question"]:
            return "report"
        rows = s["observations"]["business"]
        late = any(row["visible"] > row["occurred"] for row in rows)
        if s["mode"] == "workflow" or (s["mode"] in ("timed", "agent") and late):
            return "visibility"
        return "report"
    remaining = [key for key in ("account", "business") if key not in s["observations"]]
    if not remaining:
        return "compare"
    if len(s["tools"]) >= 2:
        raise RuntimeError("流水查询超过预算")
    if s["mode"] == "agent":
        key = gateway.choose(remaining, s["question"])
        if key not in remaining:
            raise ValueError("禁止执行未授权或重复的动作")
        return key
    return remaining[0]


# endregion route


# region ask
def ask(db, *, order=None, rule_code=None, mode="agent", question="",
        tenant="demo-a", day="2026-03-01", at="10:05"):
    if order is not None:
        return investigate(db, order, at, tenant=tenant, mode=mode, question=question, day=day)
    if mode not in ("rules", "workflow", "timed", "agent"):
        raise ValueError("未知的调查模式")
    actions = ["rules"] if rule_code else []
    doc = rules.by_code(rule_code, tenant, day, db=db) if rule_code else None
    return {
        "status": "rule" if doc else "clarify",
        "rule": doc["id"] if doc else "",
        "summary": doc["text"] if doc else "请提供可用的规则编号或待查订单号。",
        "state": "DONE", "tools": actions, "trace": actions + ["DONE"], "evidence": [],
    }


# endregion ask


# region retrieve
def retrieve(db, tenant, day, status, question):
    code = rules.rule_for(status)
    if not code:
        return {}
    expected = rules.by_code(code, tenant, day, db=db)
    hits = rules.search(f"{code} {question[:120]}", tenant, day, db=db)
    for hit in hits:
        if expected and hit["tenant"] == tenant and hit["id"] == expected["id"]:
            return expected
    return {}


# endregion retrieve


def valid_business(row, s):
    return (
        row["order_id"] == s["order"]
        and row["side"] == "business"
        and row.get("tenant", s["tenant"]) == s["tenant"]
        and isinstance(row["tx_id"], str)
        and re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,39}", row["tx_id"]) is not None
        and type(row["cents"]) is int
        and 0 < row["cents"] <= 10**9
        and ledger.minute(row["occurred"])
        <= ledger.minute(row["visible"])
        <= ledger.minute(s["at"])
    )


# region edges
def build(saver, db, model, source, business, emit):
    def plan(s):
        return {"chosen": route(s, model) if source else "compare"}

    # region read
    def read(s):
        key = s["chosen"]
        emit(key)
        rows = [r for r in source if r["side"] == key]
        if key == "business":
            try:
                if s["fault"] == "timeout":
                    raise TimeoutError
                if business is not None:
                    rows = business(s["order"], s["at"], s["tenant"])
                    if not isinstance(rows, list) or not all(valid_business(r, s) for r in rows):
                        raise ValueError("业务读数不可信")
            except (TimeoutError, ValueError, KeyError, TypeError):
                rows = None
                emit("business_unknown")
        return {"observations": {**s["observations"], key: rows}, "tools": s["tools"] + [key]}

    # endregion read

    def compare(s):
        obs = s["observations"]
        right = obs.get("business", [])
        entries = obs.get("account", []) + (right or [])
        entries.sort(key=lambda r: (r["occurred"], r["tx_id"]))
        facts = ledger.compare(
            s["order"],
            s["at"],
            entries,
            timeout=right is None,
            grace=rules.grace(s["tenant"], s["day"]),
        )
        emit("compare:" + facts["status"])
        return {"facts": facts}

    # region followup
    def search(s):
        emit("rules")
        clause = retrieve(db, s["tenant"], s["day"], s["facts"]["status"], s["question"])
        update = {"clause": clause, "tools": s["tools"] + ["rules"]}
        if route(s, model) == "visibility":
            emit("visibility")
            update["tools"].append("visibility")
            update["extra_rule"] = rules.by_code("R08", s["tenant"], s["day"], db=db) or {}
        return update

    # endregion followup

    def report(s):
        facts, clause = s["facts"], s.get("clause", {})
        if missing_rule(s):
            emit("missing_rule")
            return {"summary": "适用条款未命中，暂不自动出具结论。", "action": "请人工核对条款"}
        composer = model if clause else Gateway()
        draft = composer.compose(s["question"], facts, clause)
        summary, action = render(draft, facts)
        if extra := s.get("extra_rule"):
            summary += f" 回放依据 [{extra['id']}] {extra['text']}"
        emit("report:" + composer.kind)
        return {"summary": summary, "action": action}

    # region pause
    def review(s):
        note = interrupt({"order": s["order"], "summary": s["summary"]})
        return {"note": note}

    # endregion pause

    def after_compare(s):
        if s["mode"] == "rules" or s["facts"]["status"] == "not_found":
            return "report"
        return "search"

    def missing_rule(s):
        return ("rules" in s["tools"] and not s["clause"]) or (
            "visibility" in s["tools"] and not s["extra_rule"]
        )

    def after_report(s):
        if s["facts"]["review"] or missing_rule(s):
            return "review"
        return END

    graph = StateGraph(Case)
    for node in (plan, read, compare, search, report, review):
        graph.add_node(node)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", lambda s: "compare" if s["chosen"] == "compare" else "read")
    graph.add_edge("read", "plan")
    graph.add_conditional_edges("compare", after_compare)
    graph.add_edge("search", "report")
    graph.add_conditional_edges("report", after_report)
    graph.add_edge("review", END)
    return graph.compile(checkpointer=saver)


# endregion edges


def _config(task_id):
    return {"configurable": {"thread_id": task_id}, "recursion_limit": 16}


def _connect(db):
    conn = sqlite3.connect(db, timeout=10)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS rec_tasks ("
        "task_id TEXT PRIMARY KEY, tenant TEXT NOT NULL, result TEXT NOT NULL)"
    )
    return conn


def _load(conn, tenant, task_id):
    row = conn.execute(
        "SELECT result FROM rec_tasks WHERE tenant=? AND task_id=?", (tenant, task_id)
    ).fetchone()
    if row is None:
        raise LookupError("无可见任务")
    return json.loads(row[0])


def tasks(db, *, tenant="demo-a"):
    with closing(_connect(db)) as conn:
        return [
            json.loads(row[0])
            for row in conn.execute(
                "SELECT result FROM rec_tasks WHERE tenant=? ORDER BY rowid DESC", (tenant,)
            )
        ]


def detail(db, task_id, *, tenant="demo-a"):
    with closing(_connect(db)) as conn:
        return _load(conn, tenant, task_id)


def investigate(
    db: Path,
    order: str,
    at: str = "10:05",
    *,
    tenant="demo-a",
    mode="agent",
    question="",
    fault="",
    day="2026-03-01",
    business=None,
    live=False,
    on_step=None,
    _task_id=None,
    trace_id="",
    diagnostics=None,
):
    started = perf_counter()
    if mode not in ("agent", "workflow", "timed", "rules") or fault not in (
        "",
        "timeout",
        "model",
        "invalid",
    ):
        raise ValueError("未知的调查模式或故障类型")
    if not isinstance(order, str) or not order.strip():
        raise ValueError("订单编号不能为空")
    date.fromisoformat(day)
    source = ledger.rows(db, order, at, tenant)
    model = Gateway(live=live, fault=fault)
    trace = []

    def emit(step):
        trace.append(step)
        if on_step:
            on_step(step)

    # region start
    task_id = _task_id or uuid4().hex
    initial = Case(
        order=order,
        at=at,
        tenant=tenant,
        day=day,
        mode=mode,
        question=question[:240],
        fault=fault,
        observations={},
        tools=[],
    )
    with SqliteSaver.from_conn_string(str(db) + ".graph.sqlite3") as saver:
        graph = build(saver, db, model, source, business, emit)
        end = graph.invoke(initial, _config(task_id))
    state = "WAITING_REVIEW" if end.get("__interrupt__") else "DONE"
    # endregion start
    trace.append(state)
    facts = end["facts"]
    result = {
        "task_id": task_id,
        "trace_id": trace_id,
        "diagnostics": list(diagnostics or []),
        "order": order,
        "at": at,
        "day": day,
        "mode": mode,
        "state": state,
        "status": facts["status"],
        "evidence": facts["proof"],
        "facts": facts,
        "rule": end.get("clause", {}).get("id", ""),
        "extra_rule": end.get("extra_rule", {}).get("id", ""),
        "summary": end["summary"],
        "action": end["action"],
        "trace": trace,
        "tools": end["tools"],
        "model": model.kind,
        "tokens": model.tokens,
        "attempts": model.attempts,
        "usage": model.usage,
        "known_tokens": model.known_tokens,
        "unknown_attempts": model.unknown_attempts,
        "note": "",
        "elapsed_ms": round(1000 * (perf_counter() - started), 2),
    }
    with closing(_connect(db)) as conn, conn:
        conn.execute(
            "INSERT INTO rec_tasks VALUES (?,?,?)",
            (task_id, tenant, json.dumps(result, ensure_ascii=False)),
        )
    if on_step:
        on_step(state)
    return result


# region resume
def resume(db, task_id, note, *, tenant="demo-a"):
    note = note.strip()
    if not 1 <= len(note) <= 300:
        raise ValueError("请填写 1 至 300 字复核意见")
    with closing(_connect(db)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        record = _load(conn, tenant, task_id)
        if record["state"] == "REVIEWED" and record["note"] == note:
            return record
        if record["state"] != "WAITING_REVIEW":
            raise ValueError("任务不在待复核状态")
        cfg = _config(task_id)
        with SqliteSaver.from_conn_string(str(db) + ".graph.sqlite3") as saver:
            graph = build(saver, db, Gateway(), [], None, lambda step: None)
            snapshot = graph.get_state(cfg)
            if snapshot.next == ("review",):
                values = graph.invoke(Command(resume=note), cfg)
            else:
                values = snapshot.values
            if not values.get("note") or values.get("tenant") != tenant:
                raise ValueError("未找到可用的复核检查点")
            if values["note"] != note:
                raise ValueError("检查点已有其他意见，请用首次提交的内容恢复")
        record.update(state="REVIEWED", note=note, trace=record["trace"] + ["REVIEWED"])
        conn.execute(
            "UPDATE rec_tasks SET result=? WHERE task_id=? AND tenant=?",
            (json.dumps(record, ensure_ascii=False), task_id, tenant),
        )
        return record


# endregion resume
