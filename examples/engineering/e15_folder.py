"""四份样本放在新建的临时目录中，重复运行不会修改已有文件。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import BaseModel, Field


class Record(BaseModel):
    source: str
    title: str = Field(min_length=1, max_length=80)
    body: str


def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


def ingest(folder: Path) -> tuple[list[Record], list[tuple[str, str]]]:
    valid = []
    failures = []
    for path in sorted(folder.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8-sig")
            title, body = parse(text)
            record = Record(source=path.name, title=title, body=body)
        except (OSError, ValueError) as exc:
            failures.append((path.name, type(exc).__name__))
        else:
            valid.append(record)
    return valid, failures


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        print("空目录", ingest(root))
        (root / "a.md").write_text("# 接口\n说明", encoding="utf-8")
        (root / "b.md").write_text("缺标题", encoding="utf-8")
        (root / "c.md").write_bytes(b"\xff")
        (root / "d.md").write_text("# SQL", encoding="utf-8-sig")

        docs, errors = ingest(root)
        print("成功", [(doc.source, doc.title, doc.body) for doc in docs])
        print("失败", errors)
        print("再次导入结果相同", ingest(root) == (docs, errors))
