# region turn
titles = ["接口", "检索"]
for title in titles:
    print(title)
# endregion turn

# region cursor
titles = ["接口", "检索"]
items = iter(titles)
print(next(items))
print(next(items))
print(next(items, "读完了"))
print(titles)
# endregion cursor

# region stop
items = iter(["接口", "检索"])
while True:
    try:
        title = next(items)
    except StopIteration:
        break
    print(title)
print("读完了")
# endregion stop

# region reuse
titles = ["接口", "检索", "部署"]
items = iter(titles)
print(next(items))
print(list(items))
print(list(items))
print(list(titles))
# endregion reuse


# region pause
def pages():
    print("准备第一页")
    yield "甲"
    print("准备第二页")
    yield "乙"
    print("两页都已交出")


book = pages()
print("已经创建")
print(next(book))
print(next(book))
print(next(book, "没有下一页"))
# endregion pause

# region expression
rows = [" 甲 ", " ", "乙"]
titles = (s.strip() for s in rows if s.strip())
print(next(titles))
print(list(titles))
print(list(titles))
# endregion expression


# region early
def letters():
    try:
        yield "检"
        yield "索"
    finally:
        print("清理")


parts = letters()
for piece in parts:
    print("显示", piece)
    break
print("循环已结束")
print("仍能读到", next(parts))
parts.close()
print(next(parts, "没有下一段"))
# endregion early
