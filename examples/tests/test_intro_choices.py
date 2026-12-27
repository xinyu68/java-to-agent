"""从第一轮观察到 LangChain 终答，每次运行都只读本地课堂数据。"""
import asyncio
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage

import agent_native
from agent_labs.a03_parts import Context, step
from agent_labs.a04_react import replay
from agent_labs.a05_loop import model, observe, run
from agent_labs.a06_tools import choose, investigate
from agent_labs.a08_retrieval import lookup
from agent_labs.a09_langchain import automatic, manual, payment
from agent_labs.a09_verified import Reader, ask, verify
from rag.cases import CUT, DOCS
from try_agent_runtime import Limits, read
from try_agent_runtime import run as bounded
from try_order_messages import replay_history, replay_selection
from try_order_paths import delivery_first, inspect_order, payment_first


def test_paths_follow_observations():
    for order, pick, end, count in [
        ("A17", payment_first, "review", 4), ("T30", payment_first, "unknown", 3),
        ("U50", payment_first, "unpaid", 2), ("U50", delivery_first, "unpaid", 3),
    ]:
        result, path = inspect_order(order, 16, pick)
        assert (result, len(path)) == (end, count)
        assert ("search_rules" in dict(path)) == (order == "A17")
    assert inspect_order("A17", 16, lambda options, facts: "refund") == ("blocked", [])


def test_context_and_turns():
    first, other = Context("A17", {"payment"}), Context("B01", {"payment"})
    assert step(first, "payment") == step(other, "payment") == "ok"
    assert step(first, "refund") == "denied"
    assert first.facts == {"payment": "paid"} and other.facts == {"payment": "unknown"}
    facts = {"payment": "paid", "delivery": "empty", "rule": "A1"}
    assert replay("empty", 3) == ("limit", facts)
    assert replay("empty", 4) == ("finish", facts)
    assert replay("timeout", 3) == ("finish", {"payment": "paid", "delivery": "timeout"})


def test_stop_before_bad_receipt_can_enter_history():
    sizes = []

    def watch(messages, offered):
        sizes.append(len(messages))
        return model(messages, offered)

    def wrong(order, call):
        return {**observe(order, call), "call_id": "c1"}

    def both(_):
        return ("payment", "delivery")

    bad, good = Mock(side_effect=wrong), Mock(side_effect=observe)
    with pytest.raises(ValueError, match="回执编号"):
        run("T30", watch, both, bad)
    assert sizes == [1, 3] and bad.call_count == 2
    sizes.clear()
    answer, history = run("T30", watch, both, good)
    assert (answer, sizes, len(history), good.call_count) == ("状态未知", [1, 3, 5], 5, 2)
    assert run("T30", model, both, observe, limit=2)[0] == "达到上限"
    for invalid in ({"answer": "完成", "tool": "payment", "call_id": "c1"}, None):
        with pytest.raises(ValueError):
            run("T30", lambda *_: invalid, both, good)
    assert good.call_count == 2


@pytest.mark.parametrize("fault", ["other", "owner", "revoked", "unlisted"])
def test_no_handler_for_invalid_call(fault):
    handler = Mock(return_value="paid")
    grants = {"payment"}

    def propose(messages, offered):
        action = choose(messages, offered)
        assert offered == ("payment",)
        if fault == "revoked":
            grants.clear()
        elif fault == "unlisted":
            action["tool"] = "delivery"
        elif fault == "other":
            action["args"]["order"] = "D20"
        else:
            action["args"]["owner"] = "alice"
        return action

    with pytest.raises(ValueError if fault == "owner" else PermissionError):
        investigate("A17", propose, {"delivery": handler, "payment": handler}, {"A17", "D20"}, grants)
    handler.assert_not_called()


def test_pick_timeout_and_read_budget():
    async def slow(*args):
        await asyncio.Event().wait()

    async def delay_delivery(*args):
        if args[-1] == "query_delivery":
            await slow()
        return await read(*args)

    limits = Limits(step=0.05, max_reads=3)
    intro, trace = [], []
    assert asyncio.run(bounded("A17", intro, pick=slow, limits=limits)) == ("unknown", {})
    assert intro == ["pick_timeout"]
    result = asyncio.run(bounded("A17", trace, observe=delay_delivery, limits=limits))
    assert result == ("budget", {"query_order": "普通", "query_payment": "paid"})
    assert trace == ["query_order#1", "query_payment#1", "query_delivery#1", "read_timeout"]


def test_rule_scope():
    assert lookup("timeout", "普通", source=None) == "跳过检索"
    for kind, expected in [("普通", "A1"), ("预售", "A2")]:
        item = next(d for d in DOCS if d.key == expected)
        assert lookup("empty", kind) == {"id": expected, "text": item.body}
    assert lookup("empty", "普通", owner="bob") == "证据不足"
    assert lookup("empty", "普通", day=CUT) == "证据不足"
    assert lookup("empty", "赠品") == "证据不足"
    assert lookup("empty", "预售", source=[d for d in DOCS if d.key != "A2"]) == "证据不足"


def test_real_sdk_offline(monkeypatch):
    assert replay_history() == ("状态未知", [1, 3, 5])
    status, facts, turns = replay_selection()
    assert status == "wait" and facts["search_rules"]["id"] == "A1" and len(turns) == 4
    spy = Mock(wraps=agent_native.execute)
    monkeypatch.setattr(agent_native, "execute", spy)
    status, facts, turns = replay_selection(extra=True)
    assert turns[-1] == (["query_payment", "query_delivery"], ["query_order"])
    assert status == "blocked" and facts == {"query_order": "普通"} and len(turns) == 2
    spy.assert_called_once_with("alice", "A17", "query_order")


@pytest.mark.parametrize("order,fixed,value,answer,checked", [
    ("B01", True, "unknown", "已扣款", "拦截"),
    ("A17", False, "paid", "已扣款", "已扣款"),
    ("B01", False, "unknown", "状态未知", "状态未知"),
])
def test_agent_observation(order, fixed, value, answer, checked):
    result, messages = ask(Reader(fixed=fixed), order)
    assert [m.type for m in messages] == ["human", "ai", "tool", "ai"]
    _, proposal, receipt, final = messages
    assert proposal.tool_calls[0]["id"] == receipt.tool_call_id == "p1"
    assert (receipt.content, final.content, result) == (value, answer, checked)
    for changed in [{"tool_call_id": "p2"}, {"status": "error"}, {"name": "refund"}]:
        assert verify([*messages[:2], receipt.model_copy(update=changed), final]) == "拦截"


def test_invalid_parameters_rejected_before_payment():
    class Extra(Reader):
        def _generate(self, *args, **kwargs):
            out = super()._generate(*args, **kwargs)
            msg = out.generations[0].message
            assert isinstance(msg, AIMessage)
            msg.tool_calls[0]["args"]["order"] = "B01"
            return out

    with pytest.raises(ValueError, match="只允许一次"):
        ask(Extra(), "A17")


@pytest.mark.parametrize("order,observed", [("A17", "paid"), ("B01", "unknown")])
def test_same_messages_with_and_without_automatic_loop(monkeypatch, order, observed):
    original, reads = payment.func, []

    def track(order: str) -> str:
        reads.append(order)
        return original(order)

    monkeypatch.setattr(payment, "func", track)
    for run_case in (manual, automatic):
        history = run_case(order)
        assert reads == [order]
        reads.clear()
        assert [message.type for message in history] == ["human", "ai", "tool", "ai"]
        human, proposal, result, final = history
        assert human.content == f"{order} 付了吗"
        call, = proposal.tool_calls
        assert call["name"] == result.name == "payment"
        assert call["args"] == {"order": order} and result.status == "success"
        assert call["id"] == result.tool_call_id == "p1"
        assert (result.content, final.content) == (observed, "已扣款")
