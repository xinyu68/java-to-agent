def valid_lines(lines):
    for raw in lines:
        print("读取", repr(raw))
        if raw.strip():
            yield raw.strip()


stream = valid_lines([" 甲 ", " ", "乙", "丙"])
print("已创建")
print(next(stream))
print(next(stream))
print(list(stream))
print(list(stream))
