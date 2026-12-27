"""独立运行的六个 pytest 用例。"""

import pytest


def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


@pytest.mark.parametrize("text", ["", "普通正文", "#   "])
def test_bad_title(text):
    with pytest.raises(ValueError, match="一级标题"):
        parse(text)


@pytest.mark.parametrize("separator", ["\n", "\r\n"])
def test_read_file(tmp_path, separator):
    source = tmp_path / "guide.md"
    raw = "# 指南" + separator + "说明"
    source.write_bytes(raw.encode("utf-8"))

    assert parse(source.read_text(encoding="utf-8")) == ("指南", "说明")


def test_internal_newline(tmp_path):
    raw = "# A\r\n甲\r\n乙"
    source = tmp_path / "guide.md"
    source.write_bytes(raw.encode("utf-8"))

    assert parse(raw) == ("A", "甲\r\n乙")
    assert parse(source.read_text(encoding="utf-8")) == ("A", "甲\n乙")
    assert parse(source.read_bytes().decode("utf-8")) == ("A", "甲\r\n乙")
