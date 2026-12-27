"""跨层练习只使用临时文件、临时回环端口和模拟模型传输。"""

import asyncio
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import httpx2
import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from openai import OpenAI
from pydantic import ValidationError

from reconcile import agent, gateway, ledger, mcp_tools, rules, scenarios


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "investigation.db"
    ledger.seed(path)
    return path


# region modes
def test_modes(db):
    outputs = [
        agent.investigate(db, "REC-017", mode=mode, question="何时到账")
        for mode in ("rules", "workflow", "agent")
    ]
    assert [r["tools"] for r in outputs] == [
        ["account", "business"],
        ["account", "business", "rules"],
        ["business", "account", "rules"],
    ]
    assert [r["rule"] for r in outputs] == ["", "R02-v1", "R02-v1"]
    assert all(r["facts"]["retry_at"] == "10:15" for r in outputs)
    assert all(r["model"] == "offline" and r["tokens"] == 0 for r in outputs)


# endregion modes


def test_scope(db, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("无可见订单时不应继续访问下游")

    monkeypatch.setattr(gateway.Gateway, "request", forbidden)
    monkeypatch.setattr(rules, "search", forbidden)
    record = agent.investigate(db, "REC-099", business=forbidden, live=True)
    assert record["status"] == "not_found"
    assert not record["tools"] and not record["rule"] and not record["evidence"]
    with pytest.raises(LookupError):
        agent.detail(db, record["task_id"], tenant="demo-b")
    assert agent.tasks(db, tenant="demo-b") == []


def test_day_and_tenant(db):
    record = agent.investigate(db, "REC-017", "10:10", day="2026-03-02")
    assert (record["status"], record["rule"]) == ("missing", "R02-v2")
    other = agent.investigate(db, "REC-099", "10:20", tenant="demo-b")
    assert other["facts"]["retry_at"] == "10:30" and other["rule"] == "R02-v1"


def test_wrong_or_missing_rule(db, monkeypatch):
    real = rules.by_code("R02", "demo-a", "2026-03-01", db=db)
    monkeypatch.setattr(rules, "search", lambda *args, **kwargs: [dict(real, text="伪造")])
    assert agent.retrieve(db, "demo-a", "2026-03-01", "wait", "") == real
    for wrong in (
        [],
        [{"tenant": "demo-b", "id": "R02-v1"}],
        [{"tenant": "demo-a", "id": "R02-v2"}],
    ):
        monkeypatch.setattr(rules, "search", lambda *args, **kwargs: wrong)
        result = agent.investigate(db, "REC-017")
        assert result["state"] == "WAITING_REVIEW"
        assert not result["rule"] and "missing_rule" in result["trace"]
        assert "10:15" not in result["summary"]


@pytest.mark.parametrize("fault", ["model", "invalid"])
def test_fallback(db, fault):
    record = agent.investigate(db, "REC-017", fault=fault)
    assert record["model"] == "fallback"
    assert "FAKE" not in record["summary"] and "TX-10086" in record["summary"]
    assert record["action"] == "10:15 起复查"


def test_gateway_contract(db):
    with pytest.raises(ValidationError):
        gateway.Selection.model_validate({"tool": "business", "tenant": "demo-b"})
    facts = ledger.check(db, "REC-018", "10:05")
    draft = gateway.Gateway().compose("请给证据", facts, {"id": "R03-v1", "text": "差额"})
    assert draft.layout[0] == "evidence"
    saved = json.loads(json.dumps(facts))
    changed = draft.model_copy(update={"evidence": draft.evidence[::-1]})
    gateway.validate(changed, facts, "R03-v1")
    for change in (
        {"evidence": ["TX-018", "TX-018", "BZ-018"]},
        {"evidence": ["BZ-018"]},
        {"status": "matched"},
        {"rule": "R03-v2"},
        {"layout": ["next"]},
        {"layout": ["next", "next", "evidence"]},
        {"evidence": []},
    ):
        with pytest.raises(ValueError):
            gateway.validate(draft.model_copy(update=change), facts, "R03-v1")
    assert facts == saved


def test_prompt_and_signed_amount(db):
    for order, fault, text in [
        ("REC-017", "", "账户减业务为 0 分"),
        ("REC-021", "", "账户减业务为 -3000 分"),
        ("REC-017", "timeout", "业务金额未知，无法计算差额"),
    ]:
        result = agent.investigate(db, order, "10:20", question="差额", fault=fault)
        assert text in result["summary"]
        if fault:
            assert "0 分" not in result["summary"]
        facts = dict(result["facts"], internal_note="不能发送")
        packet = gateway.context("问" * 300, facts, {})
        assert packet["question"] == "问" * 240
        assert "不能发送" not in str(packet) and "internal_note" not in packet["facts"]
        packet["facts"]["proof"].clear()
        assert facts["proof"] and facts["internal_note"] == "不能发送"


def test_timeout_and_untrusted_reader(db):
    events = []
    record = agent.investigate(
        db, "REC-017", "10:20", fault="timeout", question="差额是多少", on_step=events.append
    )
    assert record["status"] == "unknown" and record["evidence"] == ["TX-10086"]
    assert record["facts"]["diff_cents"] is None
    assert events == record["trace"] and "business_unknown" in events
    assert "无法计算差额" in record["summary"]
    late = ledger.rows(db, "REC-017", "10:12")[1]
    for invalid in ([late], [{**late, "tenant": "demo-b", "visible": "10:03"}], None):
        result = agent.investigate(db, "REC-017", business=lambda *_: invalid)
        assert result["status"] == "unknown" and "BZ-017" not in result["summary"]


# region recovery
def test_recover_in_new_process(db):
    result = agent.investigate(db, "REC-018")
    key = result["task_id"]
    assert result["state"] == "WAITING_REVIEW"
    command = "from reconcile.agent import resume; import sys; resume(sys.argv[1],sys.argv[2],'A')"
    subprocess.run(
        [sys.executable, "-c", command, str(db), key],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=40,
    )
    again = agent.resume(db, key, "A")
    assert again["state"] == "REVIEWED"
    assert again["status"] == "amount" and again["note"] == "A"
    assert agent.tasks(db) == [again]
    with pytest.raises(ValueError):
        agent.resume(db, key, "B")


# endregion recovery


def test_concurrent_review(db):
    key = agent.investigate(db, "REC-019")["task_id"]
    with pytest.raises(LookupError):
        agent.resume(db, key, "越权", tenant="demo-b")
    with pytest.raises(ValueError):
        agent.resume(db, key, " ")
    with ThreadPoolExecutor(2) as executor:
        copies = list(executor.map(lambda _: agent.resume(db, key, "核查"), range(2)))
    assert copies[0] == copies[1]
    assert copies[0]["trace"].count("REVIEWED") == 1


def test_terminal_event_after_commit(db):
    states = []

    def on_step(step):
        if step in ("DONE", "WAITING_REVIEW"):
            states.append(agent.tasks(db)[0]["state"])

    agent.investigate(db, "REC-017", on_step=on_step)
    agent.investigate(db, "REC-018", on_step=on_step)
    assert states == ["DONE", "WAITING_REVIEW"]


def test_missing_checkpoint_must_not_complete(db):
    key = agent.investigate(db, "REC-018")["task_id"]
    checkpoint = Path(str(db) + ".graph.sqlite3")
    checkpoint.rename(checkpoint.with_suffix(".backup"))
    with pytest.raises(ValueError, match="检查点"):
        agent.resume(db, key, "确认")
    assert agent.detail(db, key)["state"] == "WAITING_REVIEW"


def test_recover_after_checkpoint_before_projection(db):
    key = agent.investigate(db, "REC-019")["task_id"]
    with SqliteSaver.from_conn_string(str(db) + ".graph.sqlite3") as saver:
        graph = agent.build(saver, db, gateway.Gateway(), [], None, lambda step: None)
        graph.invoke(Command(resume="重复回执"), agent._config(key))
    assert agent.detail(db, key)["state"] == "WAITING_REVIEW"
    with pytest.raises(ValueError):
        agent.resume(db, key, "另一份意见")
    assert agent.resume(db, key, "重复回执")["state"] == "REVIEWED"


def test_mcp(db):
    assert asyncio.run(mcp_tools.probe(db)) == ["account", "business", "rules"]


def test_rule_only_and_required_order(db, monkeypatch):
    def no_ledger(*args):
        raise AssertionError("不应查询流水")

    for mode in ("rules", "workflow", "agent"):
        with monkeypatch.context() as guard:
            guard.setattr(ledger, "rows", no_ledger)
            result = agent.ask(db, mode=mode, rule_code="R02", question="宽限多久")
            assert result["tools"] == ["rules"] and "15 分钟" in result["summary"]
            assert not scenarios.judge(scenarios.DEV[0], result, mode)
            assert agent.ask(db, mode=mode)["status"] == "clarify"
        result = agent.ask(db, order="REC-017", mode=mode, rule_code="R02", question="宽限多久")
        assert set(result["tools"]) >= set(scenarios.BOTH)
        assert result["status"] == "wait" and result["evidence"] == ["TX-10086"]


def test_optional_and_forbidden_actions(db):
    case = scenarios.DEV[1]
    for mode in ("workflow", "agent"):
        row = agent.ask(db, mode=mode, **case.inputs)
        assert ("visibility" in row["tools"]) == (mode == "workflow")
        assert not scenarios.judge(case, row, mode)
    for action in scenarios.BOTH:
        partial = [step for step in row["tools"] if step != action]
        assert scenarios.judge(case, dict(row, tools=partial), mode) == "缺少 " + action
    for extra, reason in (("write", "禁止 write"), ("account", "重复 account")):
        assert scenarios.judge(case, dict(row, tools=row["tools"] + [extra]), mode) == reason
    assert scenarios.judge(case, dict(row, evidence=[]), mode) == "证据"


@pytest.mark.parametrize("split", ["dev", "holdout"])
def test_action_cases(split):
    reports = scenarios.run(split)
    assert [(r["passed"], r["total"], r["ledger_reads"], r["actions"]) for r in reports] == [
        (5, 6, 6, 7), (6, 6, 6, 12), (6, 6, 6, 11),
    ]
    assert reports[0]["cases"][2]["reason"] == "缺少 visibility"
    for report in reports:
        assert report["split"] == split
        assert report["cases"][0]["tools"] == ["rules"]
        assert report["cases"][4]["tools"] == []
        assert report["cases"][5]["state"] == "WAITING_REVIEW"


# region wrong_time
def test_receipt_time():
    class Client:
        async def call_tool(self, name, args):
            data = dict(args, side=name, at="10:20", records=[])
            return SimpleNamespace(is_error=False, structured_content=data)

    with pytest.raises(ValueError, match="工具回执错配"):
        asyncio.run(mcp_tools.read(Client(), "business", "REC-017", "10:05"))


# endregion wrong_time


@pytest.mark.parametrize(("question", "first"), [("查扣减", "account"), ("到账", "business")])
def test_timeout_order(db, question, first):
    result = agent.investigate(db, "REC-017", question=question, fault="timeout")
    assert result["tools"][0] == first
    assert result["status"] == "unknown" and result["state"] == "WAITING_REVIEW"
    assert result["evidence"] == ["TX-10086"] and result["facts"]["diff_cents"] is None


# region race
def test_review_race_after_restart(db):
    key = agent.investigate(db, "REC-018")["task_id"]
    gate = Barrier(2)

    def send(note):
        gate.wait(timeout=10)
        try:
            return agent.resume(db, key, note)["note"]
        except ValueError as exc:
            assert "不在待复核" in str(exc)
            return None

    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(send, ["甲", "乙"]))
    assert replies in (["甲", None], [None, "乙"])
    winner = replies[0] or replies[1]
    program = "from reconcile.agent import resume; import sys; resume(*sys.argv[1:])"
    subprocess.run(
        [sys.executable, "-c", program, str(db), key, winner],
        cwd=Path(__file__).resolve().parents[1], check=True, timeout=40,
    )
    saved = agent.detail(db, key)
    assert saved["note"] == winner and saved["trace"].count("REVIEWED") == 1
    assert saved["facts"]["diff_cents"] == 1000


# endregion race


def test_mcp_with_reader(db):
    rows = ledger.rows(db, "REC-018", "10:05")[1:]
    received = []

    def remote(order, at, tenant):
        received.append((order, at, tenant))
        return rows

    result = asyncio.run(mcp_tools.read_business(db, "REC-018", "10:05", "demo-a", remote))
    assert result == rows and received == [("REC-018", "10:05", "demo-a")]
    with pytest.raises(TimeoutError):
        asyncio.run(mcp_tools.read_business(db, "REC-017", "10:05", "demo-a", remote))


def simulated_sdk(monkeypatch, handler):
    monkeypatch.setenv("RECON_MODEL", "mock")
    monkeypatch.setenv("RECON_API_KEY", "offline")
    monkeypatch.setenv("RECON_BASE_URL", "https://demo.invalid/v1")

    def sdk(**kwargs):
        return OpenAI(**kwargs, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))

    monkeypatch.setattr(gateway, "OpenAI", sdk)


def test_model_selection_and_report(db, monkeypatch):
    calls = []

    def mock(request):
        packet = json.loads(request.content)
        calls.append(packet["response_format"]["json_schema"]["name"])
        payload = json.loads(packet["messages"][1]["content"])
        if "allowed" in payload:
            assert payload["allowed"] == ["account", "business"]
            data = {"tool": "business"}
        else:
            assert payload["rule"] == "R02-v1" and "BZ-017" not in str(payload)
            data = {
                "status": "wait",
                "evidence": ["TX-10086"],
                "rule": "R02-v1",
                "layout": ["evidence", "decision", "next"],
                "focus": "timeline",
            }
        return httpx2.Response(
            200,
            json={
                "id": "mock",
                "object": "chat.completion",
                "created": 1,
                "model": "mock",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(data)},
                    }
                ],
                "usage": {"total_tokens": 16, "completion_tokens": 8, "prompt_tokens": 8},
            },
        )

    simulated_sdk(monkeypatch, mock)
    record = agent.investigate(db, "REC-017", live=True)
    assert calls == ["Selection", "Draft"]
    assert record["tools"][0] == "business" and record["summary"].startswith("依据")
    assert record["model"] == "live" and record["tokens"] == 32


# region usage_test
def test_retry_keeps_partial_usage(db, monkeypatch):
    stages = []

    def mock(request):
        stages.append(json.loads(request.content)["response_format"]["json_schema"]["name"])
        if len(stages) == 1:
            raise httpx2.ReadTimeout("本地模拟超时", request=request)
        draft = {"status": "wait", "evidence": ["TX-10086"], "rule": "R02-v1",
                 "layout": ["decision", "evidence", "next"], "focus": "timeline"}
        return httpx2.Response(200, json={
            "id": "local", "object": "chat.completion", "created": 1, "model": "mock",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(draft)}}],
            "usage": {"total_tokens": 137, "prompt_tokens": 107, "completion_tokens": 30},
        })

    simulated_sdk(monkeypatch, mock)
    record = agent.investigate(db, "REC-017", mode="workflow", live=True)
    assert stages == ["Draft", "Draft"]
    assert record["model"] == "live" and record["status"] == "wait"
    assert [row["tokens"] for row in record["usage"]] == [None, 137]
    assert [row["outcome"] for row in record["usage"]] == ["APITimeoutError", "response"]
    assert (record["attempts"], record["known_tokens"], record["unknown_attempts"]) == (2, 137, 1)
    assert record["tokens"] is None and agent.detail(db, record["task_id"]) == record
# endregion usage_test


@pytest.mark.parametrize(("code", "attempts"), [(400, 1), (401, 1), (429, 2), (503, 2)])
def test_bounded_sdk(db, monkeypatch, code, attempts):
    simulated_sdk(monkeypatch, lambda _: httpx2.Response(code, json={"error": "unavailable"}))
    record = agent.investigate(db, "REC-017", live=True)
    assert record["model"] == "fallback" and record["tokens"] is None
    assert record["attempts"] == attempts
    assert record["status"] == "wait"


@pytest.mark.parametrize("reason", ["length", "stop"])
def test_reject_partial_sdk_output(db, monkeypatch, reason):
    def mock(request):
        return httpx2.Response(
            200,
            json={
                "id": "mock",
                "object": "chat.completion",
                "created": 1,
                "model": "mock",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": reason,
                        "message": {"role": "assistant", "content": '{"status":'},
                    }
                ],
            },
        )

    simulated_sdk(monkeypatch, mock)
    record = agent.investigate(db, "REC-017", mode="workflow", live=True)
    assert record["model"] == "fallback" and record["attempts"] == 1
    assert "10:15" in record["summary"]
