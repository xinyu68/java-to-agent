"""导入带字节序标记、标题逗号与跨行字段的 CSV。"""

import csv
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory


def import_csv(path: Path) -> tuple[int, int]:
    accepted = rejected = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != ["id", "title", "created"]:
            raise ValueError("表头不匹配")
        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError("列数不匹配")
                moment = datetime.fromisoformat(row["created"])
                if moment.utcoffset() is None:
                    raise ValueError("缺少时区")
            except ValueError:
                print("检查结束行", reader.line_num)
                rejected += 1
                continue
            utc_text = moment.astimezone(UTC).isoformat()
            print(row["id"], repr(row["title"]), utc_text)
            accepted += 1
    return accepted, rejected


if __name__ == "__main__":
    data = (
        "id,title,created\n"
        '007,"用户,指南",2026-03-01T10:00:00+08:00\n'
        '008,"上篇\n下篇",2026-03-01T03:00:00Z\n'
        "009,草稿,待确认\n"
    )
    with TemporaryDirectory() as folder:
        source = Path(folder) / "docs.csv"
        source.write_text(data, encoding="utf-8-sig", newline="")
        print(import_csv(source))
