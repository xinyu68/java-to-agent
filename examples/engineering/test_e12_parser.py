# region basic
import pytest

from importer.parser import parse


@pytest.mark.parametrize("raw", ["", "普通正文", "#   "])
def test_reject_bad_headings(raw):
    with pytest.raises(ValueError, match="一级标题"):
        parse(raw)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_from_file(tmp_path, newline):
    source = tmp_path / "doc.md"
    source.write_bytes(f"# 指南{newline}说明".encode("utf-8"))
    assert parse(source.read_text(encoding="utf-8")) == ("指南", "说明")


# endregion basic


# region newline
def test_internal_newline(tmp_path):
    raw = "# A\r\n甲\r\n乙"
    source = tmp_path / "windows.md"
    source.write_bytes(raw.encode("utf-8"))
    direct = parse(raw)
    from_text = parse(source.read_text(encoding="utf-8"))
    from_bytes = parse(source.read_bytes().decode("utf-8"))
    assert direct == ("A", "甲\r\n乙")
    assert from_text == ("A", "甲\n乙")
    assert from_bytes == direct


# endregion newline
