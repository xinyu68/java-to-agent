from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol


class TextSource(Protocol):
    def read(self) -> str: ...


class LocalDocument:
    def __init__(self, path: Path):
        self.path = path

    def read(self) -> str:
        return self.path.read_text(encoding="utf-8-sig")


def parse(text):
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


def summarize(source: TextSource):
    text = source.read()
    title, body = parse(text)
    return title, len(body)


if __name__ == "__main__":
    text = "# 规范\n接口"
    with StringIO(text) as source:
        print(summarize(source))
    with TemporaryDirectory() as folder:
        path = Path(folder) / "guide.md"
        path.write_text(text, encoding="utf-8-sig")
        print(summarize(LocalDocument(path)))
