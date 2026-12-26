# region pair
row = (3, "接口")
print(row)
print(len(row))
print(row[0])
print(row[1])
# endregion pair

# region comma
point = 3, "接口"
print(point)
print((3))
print((3,))
print(())
# endregion comma

# region unpack
row = (3, "接口")
line, title = row
print(line)
print(title)
# endregion unpack

# region swap
left = "入门"
right = "接口"
left, right = right, left
print(left, right)
# endregion swap

# region rows
rows = [(1, "入门"), (3, "接口")]
print(rows[1])
for line, title in rows:
    print("第", line, "行", title)
# endregion rows

# region numbered
titles = ["入门", "接口"]
for pair in enumerate(titles):
    print(pair)
# endregion numbered

# region start
titles = ["入门", "接口"]
for line, title in enumerate(titles, start=1):
    print(line, title)
# endregion start

# region kept
titles = ["入门", " ", " 接口 ", "部署"]
rows = []
for line, raw in enumerate(titles, start=1):
    title = raw.strip()
    if not title:
        continue
    rows.append((line, title))
    if len(rows) == 2:
        break
print(rows)
# endregion kept

# region mutable
row = (3, ["Java"])
row[1].append("API")
print(row)
# endregion mutable
