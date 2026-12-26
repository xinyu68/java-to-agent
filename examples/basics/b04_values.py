# region count
pages = 3
print("原有页数", pages)
pages = pages + 2
print("现在页数", pages)
# endregion count

# region saved
pages = 3
original = pages
pages = 5
print(original)
print(pages)
# endregion saved

# region plus
print(2 + 3)
print("2" + "3")
# endregion plus

# region convert
number = "0012"
print("编号", number)
print("下一页", int(number) + 1)
# endregion convert

# region groups
pages = 17
size = 5
print(pages // size)
print(pages % size)
# endregion groups
