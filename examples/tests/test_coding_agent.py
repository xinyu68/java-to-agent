import asyncio
import json
import subprocess
from types import SimpleNamespace

import httpx
import pytest
from openai import OpenAI
from pydantic import ValidationError

from coding.gate import Check, evaluate
from coding.mini.agent import online, run
from coding.mini.repo import HISTORY, checkout, locate
from coding.mini.runner import Edit, check, patch
from verify_coding_mcp import verify


def test_search_and_baseline(tmp_path):
    checkout(tmp_path)
    ctx = locate(tmp_path, "list_tasks")
    assert ctx["file"] == "history.py" and ctx["callers"] == ["api.py:5"]
    assert ctx["definition"] == HISTORY.rstrip()
    assert [case["test"] for case in check(tmp_path)] == [
        "fill_page", "limit_one", "owner", "empty"]
    with pytest.raises(ValueError):
        locate(tmp_path, "missing")


def test_existing_files_are_preserved(tmp_path):
    target = tmp_path / "history.py"
    target.write_text("existing", encoding="utf-8")
    with pytest.raises(ValueError):
        checkout(tmp_path)
    assert target.read_text("utf-8") == "existing"


def test_generated_diff_and_feedback():
    result = run()
    first, last = result["steps"]
    assert first["failures"][0] == {"test": "fill_page", "actual": ["02"],
                                    "expected": ["02", "01"]}
    assert first["failures"][1]["test"] == "limit_one"
    assert result["status"] == "REVIEW_REQUIRED" and not last["failures"]
    assert "return matched[:limit]" in last["diff"]
    assert "+    visible" not in last["diff"]


def test_stop_on_budget():
    result = run(lambda *_: {"placement": "after_limit"}, rounds=3)
    assert len(result["steps"]) == 3 and result["status"] == "STOPPED"
    assert result["steps"][-1]["failures"]
    with pytest.raises(ValueError):
        run(rounds=4)


def test_reject_extra_instruction():
    with pytest.raises(ValidationError):
        run(lambda *_: {"placement": "before_limit", "path": "api.py"})


def test_reject_untrusted_program(tmp_path):
    checkout(tmp_path)
    (tmp_path / "history.py").write_text("raise AssertionError()", encoding="utf-8")
    with pytest.raises(ValueError):
        patch(tmp_path, Edit(placement="before_limit"))
    with pytest.raises(ValueError):
        check(tmp_path)


def test_timeout_stops_iteration(monkeypatch):
    def timeout(*args, **kwargs):
        assert kwargs["timeout"] == 5
        raise subprocess.TimeoutExpired("lab", 5)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        run()


def test_offline_structured_response():
    def mock(request):
        data = json.loads(request.content)
        assert data["store"] is False
        assert data["text"]["format"]["type"] == "json_schema"
        assert json.loads(data["input"])["code"]["file"] == "history.py"
        return httpx.Response(200, json={
            "id": "resp_demo", "object": "response", "created_at": 1,
            "model": "demo", "status": "completed", "parallel_tool_calls": False,
            "tool_choice": "auto", "tools": [],
            "output": [{"type": "message", "role": "assistant", "id": "msg_demo",
                        "status": "completed", "content": [{"type": "output_text",
                        "annotations": [], "text": json.dumps({"placement": "before_limit"})}]}],
        })

    with OpenAI(api_key="sample-only", http_client=httpx.Client(
            transport=httpx.MockTransport(mock))) as client:
        report = run(online(client, "demo"))
    assert report["status"] == "REVIEW_REQUIRED" and len(report["steps"]) == 1


def test_refusal_does_not_apply_patch():
    client = SimpleNamespace(responses=SimpleNamespace(
        parse=lambda **_: SimpleNamespace(output_parsed=None)))
    with pytest.raises(ValueError):
        run(online(client, "demo"))


def test_evidence_mcp():
    asyncio.run(verify())


@pytest.mark.parametrize("outcome", ["skipped", "queued", "failure", "cancelled"])
def test_gate_uses_current_revision(outcome):
    evidence = [Check("python", "A", "success"), Check("java", "A", "success"),
                Check("contract", "B", "success"), Check("contract", "A", outcome)]
    assert evaluate("A", evidence) == ("HOLD", ["contract"])
    evidence[-1] = Check("contract", "A", "success")
    assert evaluate("A", evidence) == ("REVIEW_REQUIRED", [])
    with pytest.raises(ValueError):
        evaluate("A", evidence + evidence)
