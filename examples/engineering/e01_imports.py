from io import StringIO


class Unavailable:
    def read(self):
        raise TimeoutError("读取超时")


def parse(text):
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


def summarize_batch(sources):
    rows = []
    for name, source in sources.items():
        try:
            text = source.read()
        except (OSError, UnicodeDecodeError):
            rows.append(f"{name} 读取失败")
            continue
        try:
            title, body = parse(text)
        except ValueError:
            rows.append(f"{name} 标题错误")
        else:
            rows.append(f"{name} {title} {len(body)}")
    return rows


if __name__ == "__main__":
    inputs = {
        "a.md": StringIO("# 甲\n文"),
        "b.md": Unavailable(),
        "c.md": StringIO("# 乙"),
        "d.md": StringIO("没有标题标记"),
    }
    for row in summarize_batch(inputs):
        print(row)
