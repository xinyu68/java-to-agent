"""第六篇的反例都走实际教学入口，只用本地合成数据。"""
import sqlite3
from contextlib import closing
from decimal import Decimal
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from agent.bench import compare
from agent.domain import baseline, execute
from agent.flow import bind_target, build, config, initial
from agent_labs.a14_subgraph import build as subgraphs
from agent_labs.a14_subgraph import timeout
from agent_labs.a15_history import calls, history, latest_turn
from agent_labs.a17_checkpoint import inspect_threads
from agent_labs.a18_approval import simulate
from agent_labs.a20_idempotency import setup, submit
from agent_labs.a24_trace import can_reserve, events, summarize
from agent_labs.a25_tests import count_calls
from agent_labs.a26_evaluation import count_choices


@pytest.mark.parametrize("raw,status,route", [
    (1, "paid", "check_delivery"), (2, "unpaid", "stop_unpaid"),
    (404, "unknown", "manual_check"), (None, "unknown", "manual_check"),
])
def test_subgraph(raw, status, route):
    child, parent = subgraphs(timeout if raw is None else lambda order: {"raw": raw})
    if raw is not None:
        assert child.invoke({"id": "A17"})["raw"] == raw
    assert parent.invoke({"order": "A17"}) == {"order": "A17", "payment": status, "route": route}


def test_bad_reader():
    with pytest.raises(KeyError, match="raw"):
        subgraphs(lambda order: {})[1].invoke({"order": "A17"})


def test_pairs():
    original = [message.model_dump() for message in history]
    assert latest_turn(history) == history[2:]
    assert latest_turn(history[:-2] + history[-2:][::-1])[-1].tool_call_id == "d2"
    wrong = ToolMessage("error", tool_call_id="x1")
    for group in (history[:-1], history[:-1] + [history[-2]], history + [wrong],
                  history[:-1] + [HumanMessage("换一单")],
                  [AIMessage("", tool_calls=[calls[0], calls[0]])]):
        with pytest.raises(ValueError):
            latest_turn(group)
    assert [message.model_dump() for message in history] == original


def test_inspect(tmp_path, capsys):
    inspect_threads(str(tmp_path / "progress.db"))
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith("('inc',) False")
    assert lines[1].endswith("() False")
    assert lines[2].endswith("('review',) True")
    assert lines[3:] == ["t3 {} () False", "节点进入次数 3 -> 3"]


@pytest.mark.parametrize("latest,status,count", [
    ("sent", "stale", 0), ("timeout", "stale", 0), ("empty", "ticketed", 1),
])
def test_fresh_delivery(latest, status, count):
    assert simulate(latest) == (["empty", latest], status, count)


def test_ticket(tmp_path):
    with closing(sqlite3.connect(":memory:")) as db:
        setup(db)
        receipt, created = submit(db, "t1", "A17", "首次审批")
        assert created
        assert submit(db, "t1", "A17", "重复审批") == (receipt, False)
        with pytest.raises(ValueError, match="已绑定"):
            submit(db, "t1", "D20", "目标变化")
        assert db.execute("SELECT * FROM tickets").fetchall() == [(receipt, "t1", "A17", "首次审批")]
    path = tmp_path / "tickets.db"
    bind_target(path, "t1", "A17")
    bind_target(path, "t1", "A17")
    with pytest.raises(ValueError, match="冲突"):
        bind_target(path, "t1", "D20")


def test_cost():
    complete = summarize(events, "r1")
    assert complete["total"] == Decimal("0.00226") and complete["ms"] == 425
    assert not can_reserve(complete) and can_reserve(complete, Decimal("0.00074"))
    for partial in ({}, {"input": 430}, {"output": None}, {"input": -1, "output": 0}):
        missing = {"request": "r1", "step": "model", "attempt": 2, "ms": 180, **partial}
        bill = summarize([*events[:2], missing, {**events[0], "request": "r2"}], "r1")
        assert bill == {"known": Decimal("0.00092"), "missing": [2], "ms": 425, "total": None}
        assert not can_reserve(bill)
    with pytest.raises(ValueError, match="重复"):
        summarize([*events, events[0]], "r1")


def test_counts():
    assert count_calls(["create_ticket"]) == (1, 0, 0)
    assert count_calls(["query_order", "query_order"]) == (2, 1, 0)
    assert sum(count_choices(runs[2]) for _, runs in compare()) == 6


# region unknown
@pytest.mark.parametrize("delivery_first", [False, True])
def test_unknown_payment(tmp_path, delivery_first):
    reads = []
    writer = Mock()

    def choose(allowed, facts):
        return allowed[-1] if delivery_first else allowed[0]

    def observe(s):
        name = s["action"]
        reads.append(name)
        value = execute(s["owner"], s["order"], name)
        return {"facts": {**s["facts"], name: value}}

    app = build(InMemorySaver(), tmp_path / "case.db", choose, writer, observer=observe)
    cfg = config("x60")
    state = app.invoke(initial("x60", "alice", "X60", 25), cfg)
    assert state["status"] == "payment_unknown" and not app.get_state(cfg).interrupts
    assert state["facts"]["query_payment"] == "unknown"
    expected = ["query_order", "query_payment"]
    if delivery_first:
        assert state["facts"]["query_delivery"] == "empty"
        expected.insert(1, "query_delivery")
    assert reads == expected
    writer.assert_not_called()
    assert baseline("alice", "X60", 25).calls == ["query_order", "query_payment"]
# endregion unknown
