"""导入历史文档。右键运行即可，不读取外部文件。"""

# region parse
import re
from datetime import UTC, datetime

DOC_ID = re.compile(r"DOC-(?P<number>[0-9]{3})")


def clean_record(line: str) -> dict[str, str]:
    fields = line.split("|")
    if len(fields) != 3:
        raise ValueError("需要三列")
    code, raw_title, raw_time = fields
    match = DOC_ID.fullmatch(code.strip())
    if match is None:
        raise ValueError("编号无效")
    title = re.sub(r"\s+", " ", raw_title).strip()
    if not title:
        raise ValueError("缺少标题")

    try:
        moment = datetime.fromisoformat(raw_time.strip())
    except ValueError as exc:
        raise ValueError("日期无效") from exc
    if moment.utcoffset() is None:
        raise ValueError("缺少时区")
    return {
        "number": match["number"],
        "title": title,
        "utc": moment.astimezone(UTC).isoformat(),
    }


# endregion parse


# region load
def import_history(
    text: str,
) -> tuple[list[dict], list[tuple[int, str]]]:
    rows = []
    rejected = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(clean_record(line))
        except ValueError as exc:
            rejected.append((number, str(exc)))
    return rows, rejected


# endregion load


# region example
if __name__ == "__main__":
    history = (
        " DOC-007 | 操作  指南\tFAQ | 2026-03-01T00:30:00+08:00\n"
        "DOC-008 | 索引 | 2026-02-29T10:00:00Z\n"
        "DOC-009 | 事务 | 2026-03-01T11:00:00\n"
        "DOC-010 | 新版 | 2026-03-01T01:00:00Z"
    )
    accepted, errors = import_history(history)
    for row in accepted:
        print(row["number"], row["title"], row["utc"])
    print(errors)
# endregion example
