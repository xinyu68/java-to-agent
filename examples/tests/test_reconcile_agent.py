"""跨层练习只使用临时文件、临时回环端口和模拟模型传输。"""

import asyncio
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx2
import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from openai import OpenAI
from pydantic import ValidationError

from reconcile import agent, gateway, ledger, mcp_tools, rules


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
    for change in (
        {"evidence": ["TX-018", "TX-018", "BZ-018"]},
        {"evidence": ["BZ-018"]},
        {"status": "matched"},
        {"rule": "R03-v2"},
        {"layout": ["next"]},
    ):
        with pytest.raises(ValueError):
            gateway.validate(draft.model_copy(update=change), facts, "R03-v1")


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


@pytest.mark.parametrize(("code", "attempts"), [(400, 1), (503, 2)])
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
