# region read
titles = ["入门", "接口", "部署"]
print(titles)
print(len(titles))
print(titles[0])
print(titles[-1])
print(titles[:2])
# endregion read

# region edit
titles = ["入门", "接口"]
titles[1] = "接口说明"
print(titles)
titles.append("部署")
print(titles)
titles.insert(1, "准备")
print(titles)
# endregion edit

# region extend
more = ["接口", "部署"]
first = ["入门"]
first.append(more)
print(first, len(first))
second = ["入门"]
second.extend(more)
print(second, len(second))
# endregion extend

# region find
pages = [3, 1, 3, 5]
print(3 in pages)
print(2 in pages)
print(pages.count(3))
print(pages.index(3))
# endregion find

# region remove
pages = [3, 1, 3, 5]
pages.remove(3)
print(pages)
removed = pages.pop(1)
print(removed)
print(pages)
# endregion remove

# region filter
titles = ["入门", " ", " 接口 ", "部署"]
kept = []
for raw in titles:
    title = raw.strip()
    if title:
        kept.append(title)
print(kept)
print(titles)
# endregion filter

# region sort
pages = [3, 1, 3, 2]
ordered = sorted(pages)
print(ordered)
print(pages)
result = pages.sort()
print(pages)
print(result)
# endregion sort

# region alias
tags = ["Java"]
alias = tags
alias.append("API")
print(tags)
print(alias is tags)
alias = ["新建"]
print(tags)
print(alias)
# endregion alias

# region copy
tags = ["Java"]
backup = tags.copy()
print(backup == tags)
print(backup is tags)
backup.append("API")
print(tags)
print(backup)
# endregion copy

# region nested
groups = [["Java"], ["Python"]]
backup = groups.copy()
backup[0].append("API")
backup.append(["SQL"])
print(groups)
print(backup)
# endregion nested
