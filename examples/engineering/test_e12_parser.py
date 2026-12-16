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
