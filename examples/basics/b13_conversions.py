# region loop
names = [" 入门 ", "检索 ", " 部署"]
titles = []
for name in names:
    titles.append(name.strip())
print(titles)
# endregion loop

# region convert
names = [" 入门 ", "检索 ", " 部署"]
titles = [name.strip() for name in names]
print(titles)
print(names)
# endregion convert

# region filter
pages = [4, 0, 7, 0]
positive = [p for p in pages if p > 0]
labels = [f"{p} 页" for p in positive]
print(positive)
print(labels)
# endregion filter

# region choose
pages = [4, 0, 7, 0]
labels = [f"{p} 页" if p > 0 else "待定" for p in pages]
print(labels)
# endregion choose

# region published
docs = [
    {"title": "检索", "published": True},
    {"published": False},
    {"title": "部署", "published": True},
]
titles = []
for doc in docs:
    if doc["published"]:
        titles.append(doc["title"])

short = [doc["title"] for doc in docs if doc["published"]]
print(titles)
print(short)
print(titles == short)
# endregion published

# region keyword
docs = [
    {"title": "检索", "published": True},
    {"published": False},
    {"title": "部署", "published": True},
]
titles = [
    doc["title"]
    for doc in docs
    if doc["published"]  # 先检查是否已发布
    and "检" in doc["title"]
]
print(titles)
# endregion keyword

# region kinds
rows = [(1, "DB"), (2, "AI"), (3, "DB")]
tags = [tag for key, tag in rows]
unique = {tag for key, tag in rows}
by_id = {key: tag for key, tag in rows}
print(tags)
print(sorted(unique))
print(by_id)
# endregion kinds

# region conflict
rows = [(7, "初稿"), (8, "目录"), (7, "终稿")]
last = {key: title for key, title in rows}
first = {}
duplicates = []
for key, title in rows:
    if key in first:
        duplicates.append(key)
        continue
    first[key] = title
print(last)
print(first)
print(duplicates)
# endregion conflict

# region nested
groups = [["DB", "AI"], [], ["API"]]
flat = []
for group in groups:
    for tag in group:
        flat.append(tag)

tags = [tag for group in groups for tag in group]
print(flat)
print(tags)
# endregion nested

# region fresh
shared = [[]] * 3
separate = [[] for _ in range(3)]
shared[0].append("A")
separate[0].append("A")
print(shared)
print(separate)
# endregion fresh

# region index
docs = [
    {"id": 1, "title": "检索", "published": True},
    {"id": 2, "title": "草稿", "published": False},
    {"id": 3, "title": "部署", "published": True},
]
published = [doc for doc in docs if doc["published"]]
titles = [doc["title"] for doc in published]
by_id = {doc["id"]: doc["title"] for doc in published}
lengths = [len(title) for title in titles]
print(titles)
print(by_id)
print(lengths)
print(sum(lengths))
# endregion index
