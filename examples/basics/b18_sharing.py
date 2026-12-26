# region alias
tags = ["技术"]
other = tags
print(other is tags)

other.append("匹配")
print(tags)

other = ["已读"]
print(other is tags)
print(tags)
# endregion alias

# region outer
tags = ["技术"]
other = tags.copy()
print(other == tags)
print(other is tags)
other.append("匹配")
print(tags)
print(other)
# endregion outer

# region shallow
doc = {"title": "手册", "tags": ["技术"]}
view = doc.copy()
print(view is doc)
print(view["tags"] is doc["tags"])

view["title"] = "手册预览"
view["tags"].append("匹配")
print(doc["title"], doc["tags"])
print(view["title"], view["tags"])
# endregion shallow

# region selected
doc = {"title": "手册", "tags": ["技术"]}
view = doc.copy()
view["tags"] = doc["tags"].copy()
view["tags"].append("匹配")
print(view["tags"] is doc["tags"])
print(doc["tags"])
print(view["tags"])
# endregion selected

# region expand
doc = {"title": "手册", "tags": ["技术"]}
new_tags = [*doc["tags"], "匹配"]
view = {**doc, "tags": new_tags}
print(view["title"])
print(view["tags"])
print(doc["tags"])
# endregion expand


# region query
def make_hit(doc):
    return {**doc, "tags": [*doc["tags"], "匹配"]}


doc = {"title": "手册", "tags": []}
first = make_hit(doc)
second = make_hit(doc)
first["tags"].append("已读")

print(first["tags"])
print(second["tags"])
print(doc["tags"])
print(first["tags"] is second["tags"])
# endregion query

# region nested
tag = {"name": "AI", "score": 0}
doc = {"tags": [tag]}
view = {"tags": doc["tags"].copy()}
print(view["tags"] is doc["tags"])
print(view["tags"][0] is tag)

view["tags"][0]["score"] = 1
print(doc["tags"][0]["score"])
# endregion nested

# region fromkeys
groups = dict.fromkeys(["a", "b"], [])
groups["a"].append(7)
print(groups)
print(groups["a"] is groups["b"])

separate = {key: [] for key in ("a", "b")}
separate["a"].append(7)
print(separate)
print(separate["a"] is separate["b"])
# endregion fromkeys

# region repeated
shared = [[]] * 3
independent = [[] for _ in range(3)]

shared[0].append(7)
independent[0].append(7)
print(shared)
print(independent)
# endregion repeated
