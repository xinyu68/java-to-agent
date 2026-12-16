raw = "# 接口规范\r\n支持分页查询与排序".encode("utf-8")
text = raw.decode("utf-8")
heading, separator, body = text.partition("\n")
title = heading.removeprefix("# ").strip()
preview = body.strip()[:6]
print(f"{title} · {preview}")
print(len(text), len(raw))
