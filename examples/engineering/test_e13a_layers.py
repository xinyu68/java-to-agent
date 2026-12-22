import asyncio
import json
import logging
from io import StringIO

import httpx
import pytest
from e01a_boundary import LocalDocument, summarize
from e04a_nested import ImportBatch
from e07a_network import local_api, read_document
from e07b_context import JsonLine, index, logger, request_id
from e08a_pool import observe
from e15_quality import ingest
from pydantic import ValidationError


def test_contract(tmp_path):
    file = tmp_path / "guide.md"
    file.write_text("# 规范\n接口", encoding="utf-8-sig")
    assert summarize(StringIO("# 规范\n接口")) == summarize(LocalDocument(file)) == ("规范", 2)


@pytest.mark.parametrize("value", ["3", True, 1.1])
def test_nested_path(value):
    raw = {"day": "2026-03-01", "items": [{"title": "索引", "pages": value}]}
    with pytest.raises(ValidationError) as exc:
        ImportBatch.model_validate(raw)
    problem = exc.value.errors()[0]
    assert problem["loc"] == ("items", 0, "pages")
    assert problem["type"] == "int_type"


def test_request_id_is_local():
    out = StringIO()
    handler = logging.StreamHandler(out)
    handler.setFormatter(JsonLine())
    previous = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)

    async def check():
        await asyncio.gather(index("A", "# 标题"), index("B", "不要记录文档内容"))
        assert request_id.get() == "-"
        await check_nested()
        assert request_id.get() == "-"

    try:
        asyncio.run(check())
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous)
    rows = [json.loads(line) for line in out.getvalue().splitlines()]
    assert len(rows) == 4
    for pair in (rows[:2], rows[2:]):
        good, bad = sorted(pair, key=lambda row: row["request_id"])
        assert (good["request_id"], good["event"]) == ("A", "parsed")
        assert "trace" not in good
        assert (bad["request_id"], bad["event"]) == ("B", "parse_failed")
        assert "ValueError" in bad["trace"]
    assert "不要记录文档内容" not in out.getvalue()


# region nested
async def check_nested():
    token = request_id.set("outer")
    try:
        await index("A", "# 标题")
        assert request_id.get() == "outer"
        await index("B", "不要记录文档内容")
        assert request_id.get() == "outer"
    finally:
        request_id.reset(token)


# endregion nested


# region mock
def test_injected_timeout():
    def slow(request):
        assert request.method == "GET"
        assert request.url.path == "/docs/7"
        raise httpx.ReadTimeout("上游未响应", request=request)

    transport = httpx.MockTransport(slow)
    with httpx.Client(transport=transport, base_url="https://demo.invalid") as client:
        with pytest.raises(httpx.ReadTimeout):
            client.get("/docs/7")


# endregion mock


def test_real_connections():
    with local_api() as port:
        assert read_document(port, 7) == ("HTTP/1.1 200 OK", 19, {"title": "接口"})
        assert read_document(port, 99) == ("HTTP/1.1 404 Not Found", 23, {"detail": "不存在"})
    assert observe() == ["等待连接池超时", '{"title": "接口"}', "404"]


# region batch
def test_ingest_mixed_files(tmp_path):
    cases = {
        "a.md": b"# API",
        "b.md": b"body",
        "c.md": b"\xff",
        "d.md": ("# " + "长" * 81).encode(),
        "e.md": "# 示例".encode("utf-8-sig"),
    }
    for name, raw in cases.items():
        (tmp_path / name).write_bytes(raw)
    docs, errors = ingest(tmp_path)
    assert [doc.source for doc in docs] == ["a.md", "e.md"]
    assert errors == [
        ("b.md", "ValueError"),
        ("c.md", "UnicodeDecodeError"),
        ("d.md", "ValidationError"),
    ]
    assert len(docs) + len(errors) == len(cases)


# endregion batch
