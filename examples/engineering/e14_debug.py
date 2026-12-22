from importer.parser import parse


# region reproduce
def reproduce():
    samples = [b"# API", b"\xef\xbb\xbf# SQL", b"# SDK"]
    for line, raw in enumerate(samples, 1):
        text = raw.decode("utf-8")
        try:
            title, _ = parse(text)
        except ValueError as exc:
            print("失败", line, exc)
        else:
            print(title)


# endregion reproduce


# region fixed
def read_titles(samples: list[bytes]) -> list[tuple[int, str]]:
    results = []
    for line, raw in enumerate(samples, 1):
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            results.append((line, "解码失败"))
            continue
        try:
            title, _ = parse(text)
        except ValueError:
            results.append((line, "标题错误"))
        else:
            results.append((line, title))
    return results


# endregion fixed


if __name__ == "__main__":
    reproduce()
    print(read_titles([b"\xef\xbb\xbf# A", b"\xff", b"# B"]))
