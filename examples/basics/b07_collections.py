rows = [
    {"id": 7, "title": "索引", "tags": ["DB", "Java"]},
    {"id": 9, "title": "检索", "tags": ["DB", "AI"]},
]
by_id = {}
tags = set()
for row in rows:
    doc_id = row["id"]
    if doc_id in by_id:
        raise ValueError(f"重复编号 {doc_id}")
    by_id[doc_id] = row
    tags.update(row.get("tags", []))

first, second = (7, 9)
print(by_id[first]["title"], by_id[second]["title"])
print(sorted(tags))
print(by_id.get(10))
