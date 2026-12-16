def first_valid(titles: list[str], limit: int) -> list[tuple[int, str]]:
    rows = []
    if limit <= 0:
        return rows
    for line, raw in enumerate(titles, start=1):
        title = raw.strip()
        if not title:
            continue
        rows.append((line, title))
        if len(rows) == limit:
            break
    return rows


print(first_valid(["入门", " ", " 接口 ", "部署"], 2))
