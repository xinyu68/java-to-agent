content = "# 接口规范\r\n支持分页查询与排序"
raw = content.encode("utf-8")
text = raw.decode("utf-8")
parts = text.partition("\n")
heading, separator, body = parts
title = heading.removeprefix("# ")
title = title.strip()
preview = body.strip()[:6]
print(f"{title} · {preview}")
print(len(text), len(raw))
