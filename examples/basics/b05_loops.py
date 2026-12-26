# region branch
pages = 3
if pages > 0:
    print("开始打印")
    print("页数", pages)
else:
    print("没有内容")
print("检查结束")
# endregion branch

# region countdown
left = 3
while left > 0:
    print("剩余", left, "页")
    left = left - 1
print("打印完成")
# endregion countdown

# region pages
for page in range(1, 4):
    print("正在打印第", page, "页")
print("打印完成")
# endregion pages

# region skip
for page in range(1, 5):
    if page == 2:
        continue
    print(page)
# endregion skip

# region stop
for page in range(1, 5):
    if page == 2:
        break
    print(page)
# endregion stop
