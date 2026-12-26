import asyncio
import json
from pathlib import Path

import pytest

from basics import b14_registration, b14_routes, b18_lookup, b18_versions
from basics.b06_rules import parse_rule
from basics.b07_index import index_docs
from basics.b10_classes import Document
from basics.b10_exporters import Draft, DraftMixin, Markdown
from basics.b12_clean_time import import_history
from basics.b12_replace import save_index
from basics.b14_decorators import find
from basics.b18_archive import latest_by_number
from basics.b18_copies import build_index, search


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("# R03\n 正文 ", ("R03", "正文")),
        ("# R03\r\n甲\r\n乙", ("R03", "甲\r\n乙")),
        ("R03\n 正文 ", None),
        ("#   \r\n正文", None),
        ("# R03\n   ", None),
        ("# R03", None),
        (" # R03\n正文", None),
        ("## R03\n正文", None),
    ],
)
def test_rule(text, expected):
    assert parse_rule(text) == expected


def test_index_by_owner_without_confusing_missing_and_null():
    records = [
        {"owner": "甲", "id": 7, "title": "接口"},
        {"owner": "甲", "id": 8, "title": "草稿", "tags": None},
        {"owner": "乙", "id": 7, "title": "索引", "tags": ["DB", "AI"]},
    ]
    titles, matches, rejected = index_docs(records)
    assert titles == {("甲", 7): "接口", ("乙", 7): "索引"}
    assert matches == ["索引"]
    assert rejected == [(2, "标签应为列表")]
    records[-1]["owner"] = "甲"
    titles, matches, rejected = index_docs(records)
    assert titles == {("甲", 7): "接口"}
    assert matches == []
    assert rejected == [(2, "标签应为列表"), (3, "同一用户重复编号")]


def test_index_empty_and_string_tags_and_order():
    rows = [
        {"owner": "甲", "id": i, "title": str(i), "tags": tags}
        for i, tags in [(7, []), (9, ["DB"]), (2, "DB"), (1, ["DB"])]
    ]
    titles, matches, rejected = index_docs(rows)
    assert list(titles) == [("甲", 7), ("甲", 9), ("甲", 1)]
    assert matches == ["9", "1"]
    assert rejected == [(3, "标签应为列表")]


@pytest.mark.parametrize("inputs", [(" A ", "A"), ("A", " A ")])
def test_tags_belong_to_one_document(inputs):
    doc = Document.from_line("# 指南")
    other = Document("指南")
    assert doc == other and doc.tags is not other.tags
    assert not doc.tagged
    for value in [*inputs, "  "]:
        doc.add_tag(value)
    assert doc.tags == ["A"] and doc.tagged
    assert other.tags == [] and not other.tagged


def test_draft_prefix_does_not_change_markdown(monkeypatch):
    monkeypatch.setattr(Draft, "prefix", "[待审] ")
    assert str(Draft.from_line(" 索引 ")) == "[待审] # 索引"
    assert str(Markdown.from_line(" 索引 ")) == "# 索引"
    assert DraftMixin.prefix == "[草稿] "


def test_failed_save_keeps_original_and_can_retry(tmp_path):
    path = tmp_path / "index.json"
    save_index(path, {"title": "A"})
    before = path.read_bytes()
    assert json.loads(before) == {"title": "A"}
    with pytest.raises(TypeError):
        save_index(path, {"title": "B", "tags": {"DB"}})
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]
    save_index(path, {"title": "B", "tags": ["DB"]})
    assert json.loads(path.read_bytes()) == {"title": "B", "tags": ["DB"]}
    assert list(tmp_path.iterdir()) == [path]


def test_failed_replace_cleans_only_own_file(tmp_path, monkeypatch):
    path = tmp_path / "index.json"
    save_index(path, {"title": "A"})
    other = tmp_path / "unrelated.tmp"
    other.write_text("原文", encoding="utf-8")

    def deny_replace(pending, destination):
        assert pending.parent == destination.parent == tmp_path
        assert destination == path
        assert json.loads(pending.read_bytes()) == {"title": "B"}
        assert json.loads(destination.read_bytes()) == {"title": "A"}
        raise PermissionError("无法替换")

    monkeypatch.setattr(Path, "replace", deny_replace)
    with pytest.raises(PermissionError, match="无法替换"):
        save_index(path, {"title": "B"})
    assert json.loads(path.read_bytes()) == {"title": "A"}
    assert other.read_text(encoding="utf-8") == "原文"
    assert set(tmp_path.iterdir()) == {path, other}


def test_timer_preserves_result_and_error(capsys):
    assert find("部署") == ["部署"]
    with pytest.raises(TypeError):
        find(None)
    logs = capsys.readouterr().out.splitlines()
    assert len(logs) == 2
    assert all(line.startswith("检索 · find 耗时 ") for line in logs)


def test_order_controls_sync_audit(monkeypatch, capsys):
    assert b14_registration.routes["/draft"] is b14_registration.draft.__wrapped__
    assert b14_registration.routes["/draft"]() == 1
    assert capsys.readouterr().out == ""
    monkeypatch.setattr(b14_registration, "routes", {})

    @b14_registration.get("/draft")
    @b14_registration.audit
    def draft():
        return 1

    assert b14_registration.routes["/draft"] is draft
    assert b14_registration.routes["/draft"]() == 1
    assert capsys.readouterr().out.splitlines() == ["进入", "退出"]


def test_order_controls_async_audit(monkeypatch, capsys):
    monkeypatch.setattr(b14_routes, "routes", {})

    @b14_routes.get("/draft")
    @b14_routes.audit("漏记")
    async def draft(limit: int):
        return limit

    assert b14_routes.routes["/draft"] is draft
    assert asyncio.run(b14_routes.routes["/draft"](limit=1)) == 1
    assert capsys.readouterr().out.splitlines() == ["进入 漏记", "退出 漏记"]


def test_build_index_requires_title_and_allows_empty_body(tmp_path):
    path = tmp_path / "guide.md"
    for content in ["说明\n正文", "#   \n正文"]:
        path.write_text(content, encoding="utf-8")
        with pytest.raises(ValueError, match="guide.md 首行需要一级标题"):
            build_index(tmp_path)
    path.write_text("# 说明", encoding="utf-8")
    assert build_index(tmp_path)["guide.md"] == {"title": "说明", "body": "", "tags": []}


def test_body_search_only_when_requested(tmp_path):
    path = tmp_path / "guide.md"
    path.write_text("# 接口规范\n支持分页。", encoding="utf-8")
    data = build_index(tmp_path)
    assert search(data, "分页") == []
    first = search(data, "分页", include_body=True)
    second = search(data, "分页", include_body=True)
    first[0]["tags"].append("已读")
    assert second[0]["tags"] == ["匹配"]
    assert data["guide.md"]["tags"] == []
    assert data["guide.md"]["title"] == "接口规范"
    with pytest.raises(ValueError, match="关键词为空"):
        search(data, "  ")


def test_history_then_repeated_search():
    history = (
        "DOC-007|旧指南|2026-03-01T00:30:00+08:00\n"
        "DOC-007|新指南|2026-02-28T17:00:00Z\n"
        "DOC-007|待核对|2026-03-02T10:00:00"
    )
    accepted, errors = import_history(history)
    data = latest_by_number(accepted)
    assert errors == [(3, "缺少时区")]
    assert list(data) == ["007"]
    assert data["007"]["title"] == "新指南"
    assert data == latest_by_number(accepted[::-1])
    assert "tags" not in accepted[1] and "body" not in accepted[1]
    first = search(data, "指南")
    second = search(data, "指南")
    assert len(first) == len(second) == 1
    assert first[0]["tags"] == second[0]["tags"] == ["匹配"]
    assert first[0]["tags"] is not second[0]["tags"]
    assert data["007"]["tags"] == []
    accepted, errors = import_history(history + "Z")
    data = latest_by_number(accepted)
    assert errors == []
    assert data["007"]["title"] == "待核对"
    assert search(data, "指南") == []


def test_equal_times_keep_first_and_different_documents_have_separate_tags():
    rows, errors = import_history(
        "DOC-007|甲|2026-03-01T00:30:00+08:00\n"
        "DOC-007|乙|2026-02-28T16:30:00Z\n"
        "DOC-008|丙|2026-02-28T17:00:00Z"
    )
    assert errors == []
    data = latest_by_number(rows)
    assert data["007"]["title"] == "甲"
    assert latest_by_number(rows[::-1])["007"]["title"] == "乙"
    assert data["007"]["tags"] is not data["008"]["tags"]


def test_standalone_lookup_keeps_original_tags(tmp_path):
    path = tmp_path / "guide.md"
    path.write_text("接口\n正文", encoding="utf-8")
    with pytest.raises(ValueError, match="guide.md 首行需要一级标题"):
        b18_lookup.build_index(tmp_path)
    path.write_text("# 接口\nHTTP 分页", encoding="utf-8")
    index = b18_lookup.build_index(tmp_path)
    assert index == build_index(tmp_path)
    assert b18_lookup.search(index, "分页") == []
    first = b18_lookup.search(index, " http ", include_body=True)
    second = b18_lookup.search(index, "分页", include_body=True)
    first[0]["tags"].append("已读")
    assert second[0]["tags"] == ["匹配"]
    assert index["guide.md"]["tags"] == []
    with pytest.raises(ValueError, match="关键词为空"):
        b18_lookup.search(index, "  ")


def test_standalone_archive_matches_import_and_version_selection():
    lines = [
        "DOC-007|旧指南|2026-03-01T00:30:00+08:00",
        "",
        "DOC-007|新  指南|2026-02-28T17:00:00Z",
        "DOC-007|同一时刻|2026-03-01T01:00:00+08:00",
        "DOC-007|待核对|2026-03-02T10:00:00",
        "DOC-008|日期错误|2026-02-29T00:00:00Z",
        "DOC-008|新文档|2026-03-01T10:00:00Z",
    ]
    records, rejected = import_history("\n".join(lines))
    expected = latest_by_number(records)
    index, errors = b18_versions.archive(lines)
    assert errors == rejected == [(5, "缺少时区"), (6, "日期无效")]
    assert index.keys() == expected.keys()
    assert index["007"]["title"] == expected["007"]["title"] == "新 指南"
    assert index["007"]["tags"] is not index["008"]["tags"]
    hit = b18_versions.search(index, "指南")[0]
    hit["tags"].append("已读")
    assert b18_versions.search(index, "指南")[0]["tags"] == ["匹配"]
    assert index["007"]["tags"] == []
    lines[4] += "Z"
    corrected, errors = b18_versions.archive(lines)
    assert errors == [(6, "日期无效")]
    assert corrected["007"]["title"] == "待核对"
    assert b18_versions.search(corrected, "指南") == []
