"""多智能体篇的换版、停读、授权、调用预算与批量回归。"""
import asyncio

import pytest
from pydantic import ValidationError

from multi_case.bench import score
from multi_labs.u08_loader import KEYWORDS, handle, read_skill
from multi_labs.u10_execute import execute, planner
from multi_labs.u14_router import route
from multi_labs.u15_supervisor import investigate
from multi_labs.u17_graph import build
from try_multi_trace import investigate as batch
from try_skill_snapshot import Release, payment_request, stamp


def test_confirm_before_reading(tmp_path):
    catalog = {name: read_skill(name) for name in KEYWORDS}
    v1, v2 = Release(1, stamp("检查")), Release(2, stamp("补充"))
    file = tmp_path / "payment.md"
    calls = []
    assert payment_request(file, v2, v1, catalog, calls) == "changed"
    assert payment_request(file, v2, v2, catalog, calls, can_read=False) == "denied"
    file.write_text("其他", "utf8")
    assert payment_request(file, v2, v2, catalog, calls) == "mismatch"
    assert calls == []
    file.write_text("补充", "utf8")
    assert payment_request(file, v2, v2, catalog, calls) == "payment-check | 补充 | A17 paid"
    assert calls == ["payment-check"]


def test_ambiguity_has_no_side_effect():
    calls = []
    actions = {"payment-check": lambda: calls.append("查询") or "已付款"}
    assert handle("扣款和退款", KEYWORDS, activate=pytest.fail, actions=actions) == "请明确一个任务"
    assert handle("退款", KEYWORDS, activate=pytest.fail).endswith("无权执行")
    assert handle("支付和扣款", KEYWORDS, actions=actions).endswith("已付款")
    assert calls == ["查询"]


@pytest.mark.parametrize("reverse", [False, True])
def test_stop_on_unpaid(reverse):
    trace = []
    facts = execute("U50", planner(reverse), trace=trace)
    assert facts["query_payment"] == "unpaid"
    if reverse:
        assert facts["query_delivery"] == "empty"
        assert trace == ["读取 query_order", "读取 query_delivery", "读取 query_payment"]
    else:
        assert "query_delivery" not in facts
        assert trace == ["读取 query_order", "读取 query_payment", "跳过 query_delivery"]


def test_reject_before_first_action():
    log = []
    with pytest.raises(ValidationError):
        execute("A17", planner() | {"owner": "bob"}, trace=log)
    with pytest.raises(ValueError, match="顺序"):
        execute("A17", {"actions": ["query_order", "query_payment", "query_payment"]}, trace=log)
    assert log == []


@pytest.mark.parametrize("selected,grants", [
    ({"policy"}, None), (None, {"policy"}), (set(), None), (None, set()),
])
def test_router_denies_whole_request(selected, grants):
    trace = []
    assert route("P40", "只查预售", lambda _: ["payment", "policy"],
                 selected=selected, grants=grants, trace=trace) == "denied"
    assert not trace
    assert route("P40", "预售", lambda _: ["policy", "policy"], grants={"policy"},
                 selected={"policy"}, trace=trace) == [("policy", "A2")]
    assert trace == ["policy"]


@pytest.mark.parametrize("order,limit,expected,cost,tools", [
    ("P40", 4, "missing_rule", 4, ["read_trade"]),
    ("P40", 5, "missing_rule", 5, ["read_trade"]),
    ("P40", 6, "missing_rule", 5, ["read_trade"]),
    ("P40", 7, "presale", 7, ["read_trade", "read_rule"]),
    ("T30", 6, "unknown", 4, ["read_trade"]),
])
def test_shared_budget(order, limit, expected, cost, tools):
    events = []
    _, status = investigate(order, limit, trace=events)
    assert status == expected
    assert [n for k, n, _ in events if k == "tool"] == tools
    assert [v for k, _, v in events if k == "model"] == list(range(limit - 1, limit - cost - 1, -1))


@pytest.mark.parametrize("mode", ["fixed", "single", "team"])
def test_partial_failure(mode):
    bad, good = asyncio.run(batch(mode, wrong=True))
    assert [bad["order"], good["order"]] == ["P40", "T30"]
    assert [bad["status"], good["status"]] == ["unavailable", "unknown"]
    assert not bad["facts"] and len(bad["trace"]) == 1
    assert bad["trace"][0]["error"] == "wrong_order"
    assert good["facts"]["query_delivery"] == "timeout"


def test_unpaid_optional_does_not_mean_unrestricted():
    row = {"order": "U50", "status": "unpaid", "facts": {
        "query_order": "普通", "query_delivery": "empty", "query_payment": "unpaid",
    }}
    steps = row["trace"] = [{"role": "single", "tool": name} for name in row["facts"]]
    assert score([row], ["U50"], ["unpaid"]) == (True, True)
    steps[1], steps[2] = steps[2], steps[1]
    assert score([row], ["U50"], ["unpaid"]) == (True, False)
    assert score([row], ["U50"], []) == (False, False)


def test_sent_needs_no_rule():
    updates = list(build().stream({"order": "D20"}, stream_mode="updates", version="v1"))
    assert updates == [{"investigate": {"delivery": "sent"}}, {"reviewer": {"result": "delivered"}}]
