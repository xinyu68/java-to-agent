# region signature
def reading_time(pages: int, minutes: int = 2) -> int:
    return pages * minutes


total: int = reading_time(3)
print(total)
print(reading_time(3, minutes=5))
# endregion signature


# region optional
def display(title: str | None = None) -> str:
    if title is None:
        return "未填写"
    return "标题=" + title


print(display())
print(display(None))
print(display(""))
print(display("排错"))
# endregion optional


# region missing
def title_of(doc: dict[str, str] | None) -> str:
    if doc is None:
        return "未找到"
    return doc.get("title", "缺标题")


print(title_of(None))
print(title_of({}))
print(title_of({"title": "排错"}))
# endregion missing


# region narrow
def clean_id(raw: int | str | None) -> str:
    if raw is None:
        return "缺失"
    if isinstance(raw, bool):
        return "非法"
    if isinstance(raw, str):
        text = raw.strip()
    else:
        text = str(raw)
    if text.isdecimal():
        return text
    return "非法"


values: list[int | str | None] = [
    None,
    " 007 ",
    8,
    True,
    "x",
]
for value in values:
    print(clean_id(value))
# endregion narrow


# region generic
def first[T](items: list[T]) -> T | None:
    if items:
        return items[0]
    return None


empty: list[str] = []
print(first([0, 1]))
print(first(["标题"]))
print(first(empty))
# endregion generic
