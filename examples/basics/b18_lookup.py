from pathlib import Path
from tempfile import TemporaryDirectory


def build_index(folder):
    index = {}
    for path in sorted(folder.glob("*.md")):
        if not path.is_file():
            continue
        raw = path.read_text(encoding="utf-8")
        heading, _, body = raw.partition("\n")
        title = heading.removeprefix("# ").strip()
        if not heading.startswith("# ") or not title:
            raise ValueError(f"{path.name} 首行需要一级标题")
        index[path.name] = {
            "title": title,
            "body": body.strip(),
            "tags": [],
        }
    return index


def search(index, query, *, include_body=False):
    word = query.strip().casefold()
    if not word:
        raise ValueError("关键词为空")
    hits = []
    for doc in index.values():
        text = doc["title"]
        if include_body:
            text += "\n" + doc["body"]
        if word in text.casefold():
            tags = [*doc["tags"], "匹配"]
            hits.append({**doc, "tags": tags})
    return hits


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        root = Path(folder)
        samples = {
            "guide.md": "# 接口规范\n支持 HTTP 分页。",
            "index.md": "# 数据库索引\n检索前先建索引。",
        }
        for name, content in samples.items():
            path = root / name
            path.write_text(content, encoding="utf-8")
        data = build_index(root)

    print(list(data))
    print(search(data, "分页"))
    first = search(data, "分页", include_body=True)
    second = search(data, " http ", include_body=True)
    print(first[0]["title"], first[0]["tags"])
    print(first[0]["tags"] is second[0]["tags"])
    first[0]["tags"].append("已读")
    print(first[0]["tags"])
    print(second[0]["tags"])
    print(data["guide.md"]["tags"])
