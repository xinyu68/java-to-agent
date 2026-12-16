from pathlib import Path


def build_index(folder: Path) -> dict:
    index = {}
    for path in sorted(folder.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title, _, body = text.partition("\n")
        index[path.name] = {
            "title": title.removeprefix("# ").strip(),
            "body": body.strip(),
            "tags": [],
        }
    return index


def search(index: dict, query: str) -> list:
    query = query.strip().casefold()
    if not query:
        raise ValueError("关键词为空")
    return [
        {**doc, "tags": [*doc["tags"], "匹配"]}
        for doc in index.values()
        if query in doc["title"].casefold()
    ]


if __name__ == "__main__":
    data = build_index(Path(__file__).resolve().parent / "data")
    print(search(data, "接口"))
    print(data["guide.md"]["tags"])
