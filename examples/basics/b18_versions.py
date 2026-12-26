import re
from datetime import UTC, datetime


def parse_line(line):
    fields = line.split("|")
    if len(fields) != 3:
        raise ValueError("需要三列")
    code, title, saved = fields
    match = re.fullmatch(r"DOC-([0-9]{3})", code.strip())
    if match is None:
        raise ValueError("编号无效")
    title = " ".join(title.split())
    if not title:
        raise ValueError("缺少标题")
    try:
        time = datetime.fromisoformat(saved.strip())
    except ValueError as error:
        raise ValueError("日期无效") from error
    if time.utcoffset() is None:
        raise ValueError("缺少时区")
    return match.group(1), title, time.astimezone(UTC)


def archive(lines):
    latest = {}
    errors = []
    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            number, title, moment = parse_line(line)
        except ValueError as error:
            errors.append((line_no, str(error)))
            continue
        old = latest.get(number)
        if old is not None and moment <= old["time"]:
            continue
        latest[number] = {
            "title": title,
            "time": moment,
            "body": "",
            "tags": [],
        }
    return latest, errors


def search(index, query):
    word = query.strip().casefold()
    if not word:
        raise ValueError("关键词为空")
    return [
        {**doc, "tags": [*doc["tags"], "匹配"]}
        for doc in index.values()
        if word in doc["title"].casefold()
    ]


if __name__ == "__main__":
    lines = [
        "DOC-007|旧指南|2026-03-01T00:30:00+08:00",
        "DOC-007|新指南|2026-02-28T17:00:00Z",
        "DOC-007|待核对|2026-03-02T10:00:00",
    ]
    data, errors = archive(lines)
    print(len(data), data["007"]["title"])
    print(errors)
    first = search(data, "指南")
    second = search(data, "指南")
    print(first[0]["tags"], second[0]["tags"])
    print(data["007"]["tags"])

    corrected = [*lines[:2], lines[2] + "Z"]
    updated, errors = archive(corrected)
    print(errors)
    print(updated["007"]["title"])
    print(search(updated, "指南"))
