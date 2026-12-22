"""第四篇可重复的离线判题。只验证业务行为，不比较模型能力。"""
import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from labs.l01_architecture import export_answer
from labs.l03_parameters import available
from labs.l04_selection import choose, hundred
from labs.l05_first import compare, reply
from labs.l06_protocol import classify
from labs.l07_prompt import score
from labs.l08_context import prepare
from labs.l09_schema import Finding, decode
from labs.l10_validation import Finding as CheckedFinding
from labs.l10_validation import sources, verify
from labs.l11_tools import call, execute
from labs.l13_routing import Scope
from labs.l14_stream import consume as collect
from labs.l15_reader import consume, failure, start, success
from labs.l16_lease import experiment
from labs.l19_evaluation import Record, diff, grade
from model_lab.providers import parse
from model_lab.replay import packet
from try_llm_limits import distribution, estimate, read_batch
from try_qa_trace import replay
from try_vision import Ticket, review


def test_scope_and_baseline():
    body = "旧版允许导出。新版禁止导出。"
    assert export_answer(body, "新版") == {
        "能否导出": "禁止导出", "原句": "新版禁止导出。", "上限": None,
    }
    assert export_answer(body + "新版允许导出。", "新版")["原句"] is None
    assert available(1296) == 900 and available(1297) == 899
    assert distribution({"分页": 2, "筛选": 1, "导出": 0}, 1, 0.6) == {"分页": 1.0}
    assert choose(hundred, 94) == ("B", Decimal("0.025"))
    assert choose(hundred, 95) is None


def test_same_transport_and_two_text_blocks(monkeypatch):
    expected = [("POST", "/v1/responses", "能排序吗")] * 2
    assert compare("能排序吗") == (expected, "支持。", "支持。")
    message = reply["output"][0]
    second = {"type": "output_text", "text": "每页数量未说明。", "annotations": []}
    monkeypatch.setitem(message, "content", [*message["content"], second])
    assert compare("能排序吗") == (expected, "支持。", "支持。每页数量未说明。")


@pytest.mark.parametrize("api", ["chat", "anthropic", "responses"])
def test_truncated_has_no_ids(api):
    body = packet(api, "tool")
    ok = parse(api, body)
    assert (ok.state, ok.call_id, ok.doc_id) == ("tool", "c7", 7)
    if api == "chat":
        body["choices"][0]["finish_reason"] = "length"
    elif api == "anthropic":
        body["stop_reason"] = "max_tokens"
    else:
        tool = next(item for item in body["output"] if item["type"] == "function_call")
        tool["status"] = "incomplete"
    cut = parse(api, body)
    assert (cut.state, cut.call_id, cut.doc_id) == ("incomplete", "", None)


def test_mixed_raw_output():
    mixed = packet("responses", "tool")
    mixed["output"].extend(packet("responses", "refusal")["output"])
    assert classify(mixed) == "拒答"
    assert parse("responses", mixed).state == "refusal"


def test_prompt_and_revision():
    assert review(Ticket(ticket="072", count=2, cents=1200)) == "通过本地规则"
    assert score(20, 50, 50) == "无依据数字"
    assert score(None, 50, 50) == "通过"
    assert score(None, 50, 70) == "漏答或答错上限"
    assert prepare({7}, {7: (2, 80)}, 50) == (["现行上限 80 条", "1000 条最少几次？"], 13)
    assert prepare(set(), {}, 50) == ([], None)
    assert len(prepare({7}, {7: (1, 500)}, 39)[0]) == 2
    assert len(prepare({7}, {7: (1, 500)}, 40)[0]) == 5


def test_schema_gate_and_version():
    part = {"type": "output_text", "text": '{"found":false,"quote":null}'}
    msg = {"type": "message", "content": [part]}
    body = {"status": "completed", "output": [msg]}
    assert decode(body) == ("无依据", Finding(found=False, quote=None))
    part["text"] = '{"quote":null}'
    with pytest.raises(ValidationError) as error:
        decode(body)
    assert error.value.errors()[0]["type"] == "missing"
    assert decode({**body, "status": "incomplete"}) == ("未完成", None)
    msg["content"].append({"type": "refusal"})
    assert decode(body) == ("拒答", None)
    for quote in ["旧版允许导出。", "允许导出"]:
        result = CheckedFinding(found=True, quote=quote)
        assert verify(sources, "新版", "能否导出", result) == "引文或版本不符"
    correct = CheckedFinding(found=True, quote="新版禁止导出。")
    assert verify(sources, "新版", "能否导出", correct) == "禁止"
    assert verify(sources, "新版", "导出上限", correct) == "资料不足"


def test_only_read_once():
    reads = []
    for raw in ['{"doc_id":"7"}', '{"doc_id":true}', '{"doc_id":7,"owner":"alice"}']:
        with pytest.raises(ValidationError):
            execute({**call, "arguments": raw}, 7, reads.append)
    assert reads == []
    assert execute(call, 7, reads.append)[0] == "call_7"
    assert reads == [7]
    with pytest.raises(PermissionError):
        asyncio.run(read_batch([("c", True)], {1}, reads.append))
    assert reads == [7]


def test_candidates_revoked_or_replaced():
    grants = {"alice": {7, 9}, "bob": {8}}
    s = Scope("alice", grants)
    assert s.dispatch("find_document", "分页") == {7: "分页规范"}
    assert s.dispatch("read_document", 8) == "拒绝"
    grants["alice"].remove(7)
    assert s.dispatch("read_document", 7) == "拒绝"
    assert s.dispatch("read_document", 7) == "停止" and not s.seen
    grants["alice"].add(7)
    s = Scope("alice", grants, remaining=6)
    assert s.dispatch("find_document", "分页") == {7: "分页规范"}
    assert s.dispatch("find_document", "排序") == {9: "排序规范"}
    assert s.dispatch("read_document", 7) == "拒绝"
    assert s.dispatch("read_document", 9) == {"body": "按时间排序。"}
    assert s.dispatch("read_document", 9) == "重复"
    assert s.dispatch("delete", 7) == "拒绝"
    assert s.remaining == 0


def test_streams_and_cleanup():
    prefix = [("delta", "好"), ("delta", "好"), ("text_done", "好好")]
    assert collect(prefix) == ("中断", "好好")
    assert collect([*prefix, ("completed", "好好")]) == ("完成", "好好")
    history = []
    assert consume(start + failure, history) == ("失败", 40)
    assert consume(start, history) == consume(start + success[:-1], history) == ("中断", 40)
    assert not history
    assert consume(start + success, history) == ("已保存", 40) and history == ["支持"]
    assert asyncio.run(experiment()) == (["A进入", "B等待", "A退出", "B进入", "B退出"], 0)


def test_retry_and_missing_usage():
    assert estimate([None, (120, 0, 8)]) is None
    assert estimate([(80, 0, 10), None]) is None
    ok, cut = replay()
    assert ok["doc_id"] == cut["doc_id"] and ok["call_id"] == cut["call_id"] == "call_demo"
    assert ok["events"] == ["chunk", "chunk", "done"] and ok["request_tokens"] == 218
    assert cut["events"] == ["chunk", "failed"] and cut["request_tokens"] is None
    for row in (ok, cut):
        assert row["request_ms"] >= row["request_first_ms"] >= 0


def test_order_independent_evaluation():
    cases = {1: "拒绝", 2: "上限70"}
    old = grade(cases, [Record(1, "A", "拒绝"), Record(2, "A", "上限50")], "A")
    new = grade(cases, [Record(2, "B", "上限70"), Record(1, "B", "拒绝", True)], "B")
    assert diff(old, new) == ([2], [1], [1])
    assert grade(cases, [Record(2, "B", "超时")], "B") == {1: "缺失", 2: "超时"}
    with pytest.raises(ValueError, match="重复题号"):
        grade(cases, [Record(1, "B", "拒绝")] * 2, "B")
    with pytest.raises(ValueError, match="批次"):
        grade(cases, [Record(2, "B", "上限70", corpus="docs-2")], "B")
