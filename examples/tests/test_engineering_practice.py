"""工程化篇从独立练习到批量导入的回归测试。"""

import asyncio
from collections import Counter
from io import StringIO
from unittest.mock import patch

import e01b_batch
import e14_debug
import httpx
import pytest
from e04b_aliases import DocumentV2
from e05_validation import Upload
from e05a_patch import apply_patch
from e08_httpx import search, simulate
from e15b_replay import import_batch
from pydantic import ValidationError

from importer.parser import parse


def test_only_readable_sources_reach_parser():
    inputs = {
        "a.md": StringIO("# 甲\n文"),
        "b.md": e01b_batch.Unavailable(),
        "c.md": StringIO("# 乙"),
    }
    with patch.object(e01b_batch, "parse", wraps=parse) as observed:
        assert e01b_batch.summarize_batch(inputs) == ["a.md 甲 1", "b.md 读取失败", "c.md 乙 0"]
        assert observed.call_count == 2
    assert e01b_batch.summarize_batch({"d.md": StringIO("正文")}) == ["d.md 标题错误"]


def test_round_trip_old_document_without_inventing_aliases():
    old = DocumentV2.model_validate_json('{"title":"A","pages":1}')
    explicit = DocumentV2(title="A", pages=1, aliases=[])
    assert old.aliases == explicit.aliases == []
    assert "aliases" not in old.model_fields_set
    assert "aliases" in explicit.model_fields_set
    for doc in (old, explicit):
        again = DocumentV2.model_validate_json(doc.model_dump_json(exclude_unset=True))
        assert again.model_fields_set == doc.model_fields_set
    assert "aliases" in DocumentV2.model_validate_json(old.model_dump_json()).model_fields_set
    with pytest.raises(ValidationError) as error:
        DocumentV2.model_validate_json('{"title":"A","pages":1,"aliases":null}')
    assert error.value.errors()[0]["loc"] == ("aliases",)


def test_patch_checks_the_merged_document():
    original = Upload(source="手册", tags=["AI"])
    with pytest.raises(ValidationError):
        Upload(public=True)
    published = apply_patch(original, {"public": True})
    assert published.public and published.source == "手册" and published.tags == ["AI"]
    assert not original.public
    assert published.model_copy(update={"source": None}).source is None
    with pytest.raises(ValidationError) as error:
        apply_patch(published, {"source": None})
    assert error.value.errors()[0]["loc"] == ()
    assert published.public and published.source == "手册"
    private = apply_patch(published, {"source": None, "public": False, "tags": [" A", "A"]})
    assert private.model_dump() == {"tags": ["A"], "public": False, "source": None}
    assert apply_patch(private, {"tags": []}).tags == []
    assert apply_patch(private, {}).tags == ["A"]
    with pytest.raises(ValidationError):
        apply_patch(private, {"publci": True})


def test_search_distinguishes_empty_items_from_service_failures():
    with httpx.Client(
        base_url="https://demo.invalid", transport=httpx.MockTransport(simulate)
    ) as client:
        assert search(client, "接口") == ["接口"]
        assert search(client, "空") == []
        for term, expected in (("错型", "list_type"), ("缺键", "missing")):
            with pytest.raises(ValidationError) as exc:
                search(client, term)
            problem = exc.value.errors()[0]
            assert (problem["loc"], problem["type"]) == (("items",), expected)
        with pytest.raises(httpx.ReadTimeout):
            search(client, "慢")
        with pytest.raises(httpx.HTTPStatusError) as failed:
            search(client, "故障")
        assert failed.value.response.status_code == 503


def test_decode_before_parsing():
    samples = [b"\xef\xbb\xbf# A", b"\xff", b"# B"]
    with patch.object(e14_debug, "parse", wraps=parse) as observed:
        assert e14_debug.read_titles(samples) == [(1, "A"), (2, "解码失败"), (3, "B")]
        assert [call.args[0] for call in observed.call_args_list] == ["# A", "# B"]
    assert e14_debug.read_titles([b"body"]) == [(1, "标题错误")]
    assert e14_debug.read_titles([b"# API", b"\xef\xbb\xbf# SQL", b"# SDK"]) == [
        (1, "API"), (2, "SQL"), (3, "SDK")
    ]


@pytest.mark.parametrize("recover", [True, False])
def test_retry_excludes_bad_content(recover):
    calls = Counter()

    async def read(key):
        calls[key] += 1
        await asyncio.sleep(0)
        if key == 2 and (not recover or calls[key] == 1):
            raise TimeoutError
        return {1: "# 甲\n文", 2: "# 乙", 3: "缺标题"}[key]

    result = asyncio.run(import_batch([1, 2, 3], read))
    assert calls == {1: 1, 2: 2, 3: 1}
    assert result.first.failed == {2: "timeout"}
    assert result.first.active == result.retry.active == 0
    assert result.first.peak_active <= 2 and result.first.peak_waiting <= 2
    assert result.rejected == {3: "ValueError"}
    assert result.accepted[1].body == "文"
    if recover:
        assert len(result.accepted) == 2
        assert result.accepted[2].title == "乙"
        assert not result.retry.failed
    else:
        assert set(result.accepted) == {1}
        assert result.retry.failed == {2: "timeout"}


def test_validation_rejection_does_not_abort_next_document():
    async def read(key):
        return "# " + "长" * (81 if key == 1 else 80)

    result = asyncio.run(import_batch([1, 2], read))
    assert result.rejected == {1: "ValidationError"}
    assert result.accepted[2].source == "2.md"
    assert not result.retry.success and not result.retry.failed
