from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import BaseModel, Field

from importer.parser import parse


class Record(BaseModel):
    source: str
    title: str = Field(min_length=1, max_length=80)
    body: str


def ingest(folder: Path) -> tuple[list[Record], list[tuple[str, str]]]:
    valid, failures = [], []
    for path in sorted(folder.glob("*.md")):
        try:
            title, body = parse(path.read_text(encoding="utf-8-sig"))
            valid.append(Record(source=path.name, title=title, body=body))
        except (OSError, ValueError) as exc:
            failures.append((path.name, type(exc).__name__))
    return valid, failures


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "a.md").write_text("# 接口\n说明", encoding="utf-8")
        (root / "b.md").write_text("缺标题", encoding="utf-8")
        (root / "c.md").write_bytes(b"\xff")
        (root / "d.md").write_text("# SQL", encoding="utf-8-sig")
        docs, errors = ingest(root)
        print([doc.title for doc in docs], errors)
