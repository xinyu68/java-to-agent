"""记录哪些样本成功解码，随后真正进入标题解析。"""


def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


def read_titles(samples):
    results = []
    entered = []
    for line, raw in enumerate(samples, 1):
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            results.append((line, "解码失败"))
            continue

        entered.append(line)
        try:
            title, _ = parse(text)
        except ValueError:
            results.append((line, "标题错误"))
        else:
            results.append((line, title))

    print(results)
    print("进入解析器的序号", entered)


if __name__ == "__main__":
    read_titles([b"\xef\xbb\xbf# A", b"\xff", b"# B"])
    read_titles([b"body", b"# C"])
    read_titles([b"\xff", b"# C"])
