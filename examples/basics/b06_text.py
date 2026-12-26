# region length
text = "打印完成"
print(text)
print(len(text))
print(len("A B"))
print(len(""))
# endregion length

# region positions
word = "Python"
print(word[0])
print(word[2])
print(word[-1])
print(word[-2])
# endregion positions

# region slices
word = "Python"
print(word[1:4])
print(word[:3])
print(word[3:])
print(word[-2:])
# endregion slices

# region stride
word = "Python"
print(word[::2])
print(word[::-1])
# endregion stride

# region preview
text = "支持分页查询与排序"
preview = text[:6]
if len(text) > 6:
    preview = preview + "…"
print(preview)
# endregion preview
