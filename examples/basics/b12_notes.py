from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as folder:
    root = Path(folder)
    first = root / "guide.md"
    other = root / "index.md"
    first.write_text("# 接口规范\n正文", encoding="utf-8")
    other.write_text("# 数据库索引", encoding="utf-8")

    for path in sorted(root.glob("*.md")):
        with path.open(encoding="utf-8") as stream:
            heading = stream.readline()
        title = heading.removeprefix("# ").strip()
        print(path.name, title)
