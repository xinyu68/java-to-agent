def search(titles: list[str], keyword: str, *, limit: int = 3,
           match_case: bool = False) -> list[str]:
    if limit < 1:
        raise ValueError("limit 必须为正数")
    needle = keyword if match_case else keyword.casefold()
    matches = []
    for title in titles:
        text = title if match_case else title.casefold()
        if needle in text:
            matches.append(title)
    return matches[:limit]


rows = ["API 规范", "api 指南", "数据库"]
options = {"limit": 1}
print(search(rows, "api", **options))
print(search(rows, "api", match_case=True))
