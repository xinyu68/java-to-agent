"""基础篇独立示例的正常路径与边界条件。"""

import asyncio
import csv
from contextlib import closing
from inspect import getgeneratorstate, signature
from pathlib import Path
from runpy import run_path

import pytest

from basics import b14_routes
from basics.b10_exporters import Draft, DraftMixin, Exporter, Markdown
from basics.b12_clean_time import clean_record, import_history
from basics.b12_csv import import_csv
from basics.b15_streams import stream
from basics.b16_resource import HeaderStream
from basics.b17_protocols import (
    Batch,
    FakeClient,
    ModelClient,
    PreviewClient,
    WrongClient,
    singleton,
    summarize,
)


def test_export_modes_and_order():
    with pytest.raises(TypeError):
        Exporter("索引")
    assert str(Markdown.from_line(" 索引 ")) == "# 索引"
    draft = Draft.from_line(" 索引 ")
    assert isinstance(draft, Draft)
    assert draft.__class__.__mro__[:4] == (Draft, DraftMixin, Markdown, Exporter)
    assert str(draft) == "[草稿] # 索引"
    assert not draft.empty
    assert Draft.from_line(" ").empty


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_csv_physical_lines(tmp_path, capsys, encoding):
    source = tmp_path / "docs.csv"
    source.write_text(
        "id,title,created\n"
        '007,"上,篇\n下篇",2026-03-01T10:00:00+08:00\n'
        "008,草稿,未知\n"
        "009,草稿,2026-03-01T10:00:00\n"
        "010,草稿\n"
        "011,草稿,2026-03-01T10:00:00Z,多余\n",
        encoding=encoding,
        newline="",
    )
    assert import_csv(source) == (1, 4)
    assert capsys.readouterr().out.splitlines() == [
        r"007 '上,篇\n下篇' 2026-03-01T02:00:00+00:00",
        "检查结束行 4",
        "检查结束行 5",
        "检查结束行 6",
        "检查结束行 7",
    ]


def test_csv_file_errors(tmp_path):
    source = tmp_path / "docs.csv"
    source.write_text("id,title,title\n", encoding="utf-8")
    with pytest.raises(ValueError, match="表头"):
        import_csv(source)
    source.write_text('id,title,created\n1,"未闭合\n', encoding="utf-8")
    with pytest.raises(csv.Error):
        import_csv(source)


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ("DOC-007x|标题|2026-01-01T00:00:00Z", "编号无效"),
        ("DOC-００７|标题|2026-01-01T00:00:00Z", "编号无效"),
        ("DOC-007| \t |2026-01-01T00:00:00Z", "缺少标题"),
        ("DOC-007|标题|2026-02-29T00:00:00Z", "日期无效"),
        ("DOC-007|标题|2026-01-01T00:00:00", "缺少时区"),
        ("DOC-007|标题", "需要三列"),
    ],
)
def test_reject_record(raw, reason):
    with pytest.raises(ValueError, match=reason) as error:
        clean_record(raw)
    if reason == "日期无效":
        assert isinstance(error.value.__cause__, ValueError)


def test_clean_batch_preserves_numbers_and_converts_offsets():
    rows, errors = import_history(
        "\n异常\n DOC-007 | 操作  指南\tFAQ | 2026-03-01T00:30:00+08:00\n"
        "DOC-008|早期|2026-02-28T16:30:00Z\n"
    )
    assert errors == [(2, "需要三列")]
    assert rows[0] == {
        "number": "007",
        "title": "操作 指南 FAQ",
        "utc": "2026-02-28T16:30:00+00:00",
    }
    assert rows[0]["utc"] == rows[1]["utc"]


def test_async_route_registration(capsys):
    assert b14_routes.routes["/docs"] is b14_routes.docs
    assert b14_routes.routes["/draft"] is not b14_routes.draft
    assert list(signature(b14_routes.docs).parameters) == ["limit"]
    asyncio.run(b14_routes.main())
    assert capsys.readouterr().out.splitlines() == [
        "True False",
        "进入 外层",
        "进入 内层",
        "退出 内层",
        "退出 外层",
        "3",
        "1",
    ]


def test_async_audit_failure(capsys):
    @b14_routes.audit("预览")
    async def fail():
        raise ValueError("故障")

    with pytest.raises(ValueError, match="故障"):
        asyncio.run(fail())
    assert capsys.readouterr().out.splitlines() == ["进入 预览", "退出 预览"]


def test_stream_lifecycle(capsys):
    parts = stream()
    assert getgeneratorstate(parts) == "GEN_CREATED"
    with closing(parts):
        for item in parts:
            assert item == "检"
            break
        assert getgeneratorstate(parts) == "GEN_SUSPENDED"
    assert getgeneratorstate(parts) == "GEN_CLOSED"
    assert next(parts, None) is None
    assert capsys.readouterr().out.splitlines() == ["连接", "读取 检", "断开"]
    assert list(stream()) == ["检", "索", "完成"]


def test_resource_release(capsys):
    manager = HeaderStream("id\n7")
    with manager as buffer:
        assert int(buffer.readline()) == 7
    assert buffer.closed
    for data in ["id\nx", "bad\n7"]:
        manager = HeaderStream(data)
        with pytest.raises(ValueError), manager as buffer:
            int(buffer.readline())
        assert manager.buffer.closed
    assert capsys.readouterr().out.splitlines() == ["退出 正常", "退出 ValueError"]


def test_protocol_clients_are_isolated():
    client = FakeClient(" 摘要 ")
    assert summarize(client, " 标题 ") == "摘要"
    assert client.calls == [("概括：标题", 12)]
    assert summarize(PreviewClient(), " 标题 ") == "概括：标题"
    blank = FakeClient(" ")
    with pytest.raises(ValueError, match="缺少标题"):
        summarize(blank, " ")
    assert blank.calls == []
    with pytest.raises(ValueError, match="空回复"):
        summarize(blank, "索引")
    assert blank.calls == [("概括：索引", 12)]
    wrong = WrongClient()
    assert isinstance(wrong, ModelClient)
    with pytest.raises(TypeError):
        summarize(wrong, "标题")
    assert singleton(0).first() == 0
    assert singleton("摘要").first() == "摘要"
    assert Batch[str]([]).first() is None


@pytest.mark.parametrize(
    ("example", "last_line"),
    [
        ("b10_exporters", "['Draft', 'DraftMixin', 'Markdown', 'Exporter', 'ABC', 'object']"),
        ("b12_csv", "(2, 1)"),
        ("b12_clean_time", "[(2, '日期无效'), (3, '缺少时区')]"),
        ("b14_routes", "1"),
        ("b15_streams", "结束"),
        ("b16_resource", "已关闭 True"),
        ("b17_protocols", "调用签名不匹配"),
    ],
)
def test_run_standalone(example, last_line, capsys, tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "basics" / f"{example}.py"
    monkeypatch.chdir(tmp_path)
    run_path(str(source), run_name="__main__")
    assert capsys.readouterr().out.splitlines()[-1] == last_line
