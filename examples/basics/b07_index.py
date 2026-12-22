def index_docs(rows):
    titles = {}
    matches = []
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
        if "DB" in labels:
            matches.append(row["title"])
    return titles, matches, rejected


if __name__ == "__main__":
    records = [
        {"owner": "甲", "id": 7, "title": "接口"},
        {"owner": "甲", "id": 8, "title": "草稿", "tags": None},
        {"owner": "乙", "id": 7, "title": "索引", "tags": ["DB", "AI"]},
    ]
    by_key, found, errors = index_docs(records)
    print(by_key[("甲", 7)], by_key[("乙", 7)])
    print(found)
    print(errors)
