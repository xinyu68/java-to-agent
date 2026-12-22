# region build
from pathlib import Path


def build_index(folder: Path) -> dict:
    index = {}
    for path in sorted(folder.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        first, _, body = text.partition("\n")
        title = first.removeprefix("# ").strip()
        if not first.startswith("# ") or not title:
            raise ValueError(f"{path.name} 首行需要一级标题")
        index[path.name] = {
            "title": title,
            "body": body.strip(),
            "tags": [],
        }
    return index


# endregion build


# region search
def search(index: dict, query: str, *, include_body: bool = False) -> list:
    word = query.strip().casefold()
    if not word:
        raise ValueError("关键词为空")
    hits = []
    for doc in index.values():
        text = doc["title"]
        if include_body:
            text += "\n" + doc["body"]
        if word in text.casefold():
            hits.append({**doc, "tags": [*doc["tags"], "匹配"]})
    return hits


# endregion search


# region example
if __name__ == "__main__":
    data = build_index(Path(__file__).resolve().parent / "data")
    print(search(data, "接口"))
    print(data["guide.md"]["tags"])
# endregion example
