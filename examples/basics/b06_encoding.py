# region lines
text = "标题\n正文"
print(text)
print(repr(text))
print(len(text))
# endregion lines

# region split
labels = "Java,,DB,"
print(labels.split(","))
print(labels.split(",", 1))
print("  Java   DB  ".split())
print("  Java   DB  ".split(" "))
# endregion split

# region join
labels = ["Java", "DB", "AI"]
print(" / ".join(labels))
print("".join(labels))
print("\n".join(labels))
# endregion join

# region parts
text = "标题\n第一段\n第二段"
print(text.split("\n", 1))
parts = text.partition("\n")
print(parts)
heading, separator, body = parts
print(heading)
print(repr(separator))
print(repr(body))
# endregion parts

# region missing
lines = ["标题", "标题\n", "\n正文"]
for text in lines:
    print(text.partition("\n"))
# endregion missing

# region endings
text = "# 接口规范\r\n正文"
parts = text.partition("\n")
heading, separator, body = parts
print(repr(heading))
print(repr(heading.strip()))
print(text.splitlines())
print(text.split("\n"))
# endregion endings

# region utf8
text = "中A"
raw = text.encode("utf-8")
print(text, len(text))
print(raw, len(raw))
print(raw.decode("utf-8"))
# endregion utf8

# region cuts
text = "中A"
raw = text.encode("utf-8")
print(text[:1])
print(raw[:1])
print(raw[:3].decode("utf-8"))
# endregion cuts

# region signature
raw = "标题".encode("utf-8-sig")
print(raw[:3])
print(repr(raw.decode("utf-8")))
print(repr(raw.decode("utf-8-sig")))
# endregion signature
