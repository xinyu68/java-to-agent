import asyncio
import json
import subprocess
from types import SimpleNamespace
from unittest.mock import patch as watch

import httpx
import pytest
from openai import OpenAI
from pydantic import ValidationError

from coding.gate import Check, evaluate
from coding.mini import agent
from coding.mini.agent import online, run
from coding.mini.repo import HISTORY, checkout, locate
from coding.mini.runner import Edit, check, patch
from verify_coding_mcp import verify
from verify_coding_review import review


def test_only_report_premature_limit():
    assert review() == ["wrong"]


def test_same_patch_on_clean_copy_only(tmp_path):
    choice = Edit(placement="before_limit")
    diffs = []
    for name in ("first", "second"):
        root = tmp_path / name
        root.mkdir()
        checkout(root)
        diffs.append(patch(root, choice))
        original = (root / "history.py").read_bytes()
        with pytest.raises(ValueError, match="基线已变化"):
            patch(root, choice)
        assert original == (root / "history.py").read_bytes()
    assert diffs[0] == diffs[1]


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


# region reject
def test_reject_extra_instruction():
    with (watch.object(agent, "check", wraps=check) as checks,
          watch.object(agent, "patch", wraps=patch) as edits):
        with pytest.raises(ValidationError) as exc:
            run(lambda *_: {"placement": "before_limit", "path": "api.py"})
        assert exc.value.errors()[0]["type"] == "extra_forbidden"
        assert checks.call_count == 1
        assert edits.call_count == 0
# endregion reject


def test_stop_when_second_proposal_still_fails():
    report = run(lambda *_: {"placement": "after_limit"}, rounds=2)
    assert report["status"] == "STOPPED"
    assert [len(s["failures"]) for s in report["steps"]] == [2, 2]
    assert run(rounds=2)["status"] == "REVIEW_REQUIRED"


def test_alias_reassignment_and_stale_line(tmp_path):
    checkout(tmp_path)
    alias = ("from history import list_tasks as fetch\n"
             "first = fetch(rows, user, 2)\n"
             "fetch = fallback\n"
             "second = fetch(rows, user, 2)\n")
    (tmp_path / "api.py").write_text(alias, "utf8")
    old = locate(tmp_path, "list_tasks")
    assert old["callers"] == ["api.py:2"]
    (tmp_path / "history.py").write_text("\n\n" + HISTORY, "utf8")
    current = locate(tmp_path, "list_tasks")
    assert old["line"] == 1 and current["line"] == 3 and old != current
    assert current["definition"] == old["definition"]
    assert current["callers"] == ["api.py:2"]
    local = "def view():\n" + "".join("    " + line for line in alias.splitlines(True))
    (tmp_path / "api.py").write_text(local, "utf8")
    assert locate(tmp_path, "list_tasks")["callers"] == ["api.py:3"]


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
