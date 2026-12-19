"""业务函数只依赖一个读取契约，文件或内存由入口选择。"""

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

from importer.parser import parse


class TextSource(Protocol):
    def read(self) -> str: ...


class LocalDocument:
    def __init__(self, path: Path):
        self.path = path

    def read(self) -> str:
        return self.path.read_text(encoding="utf-8-sig")


def summarize(source: TextSource) -> tuple[str, int]:
    title, body = parse(source.read())
    return title, len(body)


if __name__ == "__main__":
    from io import StringIO

    print(summarize(StringIO("# 规范\n接口")))
    with TemporaryDirectory() as folder:
        doc = Path(folder) / "demo.md"
        doc.write_text("# 规范\n接口", encoding="utf-8-sig")
        print(summarize(LocalDocument(doc)))
