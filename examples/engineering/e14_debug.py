from importer.parser import parse

samples = [b"# API", b"\xef\xbb\xbf# SQL", b"# SDK"]
for line, raw in enumerate(samples, 1):
    text = raw.decode("utf-8")
    try:
        title, _ = parse(text)
    except ValueError as exc:
        print("失败", line, exc)
    else:
        print(title)
