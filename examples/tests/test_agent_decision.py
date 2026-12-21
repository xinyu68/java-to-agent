from types import SimpleNamespace

import httpx
import pytest

import try_agentic_rag as search
import try_dify
import try_graph_merge
import try_middleware as hooks
from rag.cases import CUT
from rag.core import Chunk


def test_fixed_and_adaptive():
    first = search.investigate(*search.TRIAL)
    assert (first.status, first.rounds) == ("insufficient", (("A3",),))
    result = search.investigate(*search.TRIAL, search.scripted)
    assert result.evidence == "A1"
    assert result.rounds == (("A3",), ("A1", "A9", "A2"))
    presale = search.investigate("订单多久到账？", "预售", "empty", search.scripted)
    assert presale.evidence == "A2" and presale.rounds[1] == ("A2",)
    new = search.investigate(*search.TRIAL, search.scripted, day=CUT)
    assert new.evidence == "V2"
    assert all("A1" not in hits for hits in new.rounds)


@pytest.mark.parametrize("kind,delivery,status", [
    (None, "empty", "ask_kind"), ("普通", "sent", "delivered"),
    ("普通", "timeout", "unknown"),
])
def test_no_search_when_prerequisite_missing(kind, delivery, status):
    def unexpected(*_):
        pytest.fail("不能向决策器发送问题")

    result = search.investigate("A17", kind, delivery, unexpected)
    assert result.status == status and not result.rounds


def test_stop_guards_and_visibility():
    assert search.investigate(*search.TRIAL, lambda *_: "refund").status == "blocked"
    assert search.investigate(*search.TRIAL, lambda *_: "预售").status == "blocked"
    assert search.investigate(*search.TRIAL, lambda *_: "stop").status == "insufficient"
    result = search.investigate(*search.TRIAL, search.scripted, owner="bob")
    assert not result.evidence and result.status == "insufficient"
    assert len(result.rounds) == 2
    assert {x for hits in result.rounds for x in hits} == {"B1"}
    same = search.investigate("普通订单到账", "普通", "empty", search.scripted, owner="bob")
    assert len(same.rounds) == 1


def test_conflicting_revisions(monkeypatch):
    monkeypatch.setattr(search, "APPROVED", {**search.APPROVED, ("alice", "A9"): "普通"})
    result = search.investigate("普通订单到账", "普通", "empty", search.scripted)
    assert result.status == "conflict" and result.evidence is None


def test_same_id_does_not_share_approval(monkeypatch):
    other = Chunk("A1", "普通订单到账", "本店规则待确认。", owner="bob")
    monkeypatch.setattr(search, "DOCS", [other])
    result = search.investigate("普通订单到账", "普通", "empty", search.scripted, owner="bob")
    assert result.rounds == (("A1",),)
    assert result.status == "insufficient" and result.evidence is None


@pytest.mark.parametrize("status,refusal,expected", [
    ("completed", False, "A1"), ("incomplete", False, None), ("completed", True, None),
])
def test_model_contract(status, refusal, expected):
    requests = []

    def respond(**kwargs):
        requests.append(kwargs)
        part = SimpleNamespace(type="refusal" if refusal else "output_text")
        return SimpleNamespace(status=status, output_text="普通",
                               output=[SimpleNamespace(type="message", content=[part])])

    client = SimpleNamespace(responses=SimpleNamespace(create=respond))
    pick = search.model_choice(client, "offline")
    result = search.investigate(*search.TRIAL, pick)
    assert len(requests) == 1 and requests[0]["store"] is False
    assert "A3" in requests[0]["input"] and search.TRIAL[0] not in requests[0]["input"]
    assert result.evidence == expected


@pytest.mark.parametrize("owner,tool,args,state", [
    ("alice", "query_payment", {}, "success"),
    ("alice", "query_delivery", {}, "error"),
    ("alice", "query_payment", {"owner": "bob"}, "error"),
    ("bob", "query_payment", {}, "error"),
])
def test_authorization(monkeypatch, owner, tool, args, state):
    calls = []
    execute = hooks.execute

    def watch(*params):
        calls.append(params)
        return execute(*params)

    monkeypatch.setattr(hooks, "execute", watch)
    scope = hooks.Scope(owner, "A17", frozenset({"query_payment"}))
    shown, message = hooks.run(scope, tool, args)
    assert shown == [["query_payment"], ["query_payment"]]
    assert message.status == state and message.tool_call_id == "c1"
    assert message.content == ("paid" if state == "success" else "不可用")
    assert len(calls) == (1 if tool == "query_payment" and not args else 0)
    assert not hooks.query_payment.tool_call_schema.model_json_schema()["properties"]


def test_merge():
    facts = {"pay:v1": "paid"}
    assert try_graph_merge.merge(facts, facts) == facts
    assert try_graph_merge.build(facts).invoke({})["conclusion"] == "unknown"
    assert try_graph_merge.build({"send:v1": "sent"}).invoke({})["conclusion"] == "delivered"
    with pytest.raises(ValueError, match="冲突"):
        try_graph_merge.build({"pay:v1": "unpaid"}).invoke({})


@pytest.mark.parametrize("payment,route", [
    ("paid", "check_delivery"), ("unpaid", "finish_unpaid"), ("unknown", "waiting"),
    ("timeout", "review"), ("mismatch", "review"),
])
def test_workflow_api(payment, route):
    with httpx.Client(base_url="https://demo.invalid",
                      transport=httpx.MockTransport(try_dify.replay),
                      headers={"Authorization": "Bearer offline"}) as client:
        assert try_dify.workflow(client, "reader-7", payment) == ("run-" + payment, route)
