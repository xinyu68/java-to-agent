from coding.mini.repo import FILES, HISTORY, calls_in, checkout
from coding.mini.runner import check
from try_contract_review import broken, compare, compatible, resume


def test_existing_call_forms():
    assert compare(broken) == (None, 2, [], ["03", "02"])
    assert compare(compatible) == (2, None, ["03", "02"], ["03", "02"])
    indirect = 'import history\ngetattr(history, "list_tasks")(rows, user, 2)'
    assert calls_in(indirect, "history", "list_tasks") == []


def test_resume_and_guard(tmp_path):
    checkout(tmp_path)
    assert resume(tmp_path, FILES) == "等待审查"
    assert not check(tmp_path)
    assert resume(tmp_path, FILES) == "基线已变化 history.py"
    assert resume(tmp_path, {**FILES, "other": ""}) == "需要检查范围"


def test_another_change_between_requests(tmp_path):
    checkout(tmp_path)
    api = tmp_path / "api.py"
    newer = FILES["api.py"] + "# 新接口\n"
    api.write_text(newer, encoding="utf-8")
    assert resume(tmp_path, FILES) == "基线已变化 api.py"
    assert api.read_text("utf-8") == newer
    assert (tmp_path / "history.py").read_text("utf-8") == HISTORY
