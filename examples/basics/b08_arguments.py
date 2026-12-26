# region keyword
def preview(text, *, limit=3):
    return text[:limit]


print(preview("接口设计说明"))
print(preview("接口设计说明", limit=4))
# endregion keyword


# region bind
def label(title, /, page=1, *, prefix=""):
    return f"{prefix}{title} · {page}"


print(label("目录"))
print(label("目录", 2, prefix="草稿-"))
print(label("目录", page=2))
# endregion bind


# region many
def show_tags(first, *others):
    print(first)
    print(others)


show_tags("DB")
show_tags("DB", "Java", "AI")
# endregion many


# region options
def describe(title, **options):
    print(title)
    print(options)


describe("目录")
describe("目录", page=2, draft=True)
# endregion options


# region expand
def describe_page(title, page, *, draft):
    print(title, page, draft)


values = ("接口", 3)
options = {"draft": True}
describe_page("接口", 3, draft=True)
describe_page(*values, **options)
# endregion expand


# region merge
def heading(title, *, prefix=""):
    return prefix + title


options = {"prefix": "草稿-"}
chosen = options.copy()
chosen["prefix"] = "发布-"
print(heading("索引", **chosen))
print(options)
# endregion merge


# region callback
def clean(value):
    return value.strip().lower()


def format_title(text, transform):
    return "标题-" + transform(text)


print(clean("  API  "))
print(format_title("  API  ", clean))
# endregion callback


# region normalize
def normalize(
    title,
    /,
    transform=str.strip,
    *,
    prefix="",
):
    return prefix + transform(title)


values = ("  API  ",)
options = {"prefix": "文档-"}
print(normalize(*values, **options))
print(normalize("API", transform=str.lower))
print(normalize("API", str.lower, prefix="导入-"))
# endregion normalize


# region page
def search(
    titles,
    keyword,
    *,
    offset=0,
    limit=3,
    match_case=False,
):
    if offset < 0 or limit < 1:
        raise ValueError("分页范围无效")

    if not match_case:
        keyword = keyword.casefold()

    matches = []
    for title in titles:
        text = title
        if not match_case:
            text = title.casefold()
        if keyword in text:
            matches.append(title)

    return matches[offset : offset + limit]


rows = ["API 规范", "数据库", "api 指南"]
print(search(rows, "api"))
print(search(rows, "api", limit=1))
print(search(rows, "api", offset=1, limit=1))
print(search(rows, "api", match_case=True))
# endregion page
