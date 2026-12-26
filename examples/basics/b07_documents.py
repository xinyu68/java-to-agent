# region preview
for heading in ["# 接口", "接口"]:
    text = heading.removeprefix("# ")
    title = text.strip()
    print(title, heading.startswith("# "))
# endregion preview

# region rule
text = "# R03\r\n甲\r\n乙"
parts = text.partition("\n")
heading, separator, body = parts
result = None
if heading.startswith("# "):
    title = heading[2:].strip()
    body = body.strip()
    if title and body:
        result = (title, body)
print(result)
# endregion rule

# region batch
texts = [
    "# R03\n 正文 ",
    "# R03\r\n甲\r\n乙",
    "R03\n 正文 ",
    "#   \r\n正文",
    "# R03\n   ",
    "# R03",
    " # R03\n正文",
    "## R03\n正文",
]
for line, text in enumerate(texts, start=1):
    parts = text.partition("\n")
    heading, separator, body = parts
    result = None
    if heading.startswith("# "):
        title = heading[2:].strip()
        body = body.strip()
        if title and body:
            result = (title, body)
    print(line, result)
# endregion batch

# region basic
rows = [
    {"owner": "甲", "id": 7, "title": "接口"},
    {"owner": "乙", "id": 7, "title": "索引"},
]
titles = {}
for row in rows:
    key = (row["owner"], row["id"])
    titles[key] = row["title"]

print(titles)
print(titles[("甲", 7)])
print(titles.get(("乙", 8)))
# endregion basic

# region labels
rows = [
    {},
    {"tags": None},
    {"tags": []},
    {"tags": ["DB"]},
    {"tags": "DB"},
]
for row in rows:
    labels = row.get("tags", [])
    valid = isinstance(labels, list)
    print(repr(labels), valid)
# endregion labels

# region match
rows = [
    {
        "title": "索引",
        "tags": ["DB", "Java"],
    },
    {
        "title": "检索",
        "tags": ["DB", "AI"],
    },
    {
        "title": "问答",
        "tags": ["AI"],
    },
]
matches = []
tags = set()
for row in rows:
    labels = row["tags"]
    tags.update(labels)
    if "DB" in labels:
        matches.append(row["title"])
print(matches)
print(sorted(tags))
# endregion match

# region index
rows = [
    {
        "owner": "甲",
        "id": 7,
        "title": "接口",
    },
    {
        "owner": "甲",
        "id": 8,
        "title": "草稿",
        "tags": None,
    },
    {
        "owner": "乙",
        "id": 7,
        "title": "索引",
        "tags": ["DB", "AI"],
    },
    {
        "owner": "甲",
        "id": 7,
        "title": "旧版",
        "tags": ["DB", "旧"],
    },
]
titles = {}
matches = []
tags = set()
rejected = []

for line, row in enumerate(rows, start=1):
    key = (row["owner"], row["id"])
    labels = row.get("tags", [])
    if not isinstance(labels, list):
        rejected.append((line, "标签应为列表"))
        continue
    if key in titles:
        rejected.append((line, "同一用户重复编号"))
        continue

    titles[key] = row["title"]
    tags.update(labels)
    if "DB" in labels:
        matches.append(row["title"])

print(titles)
print(matches)
print(sorted(tags))
print(rejected)
# endregion index
