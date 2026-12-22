"""一次处理多个有名字的来源，保留每份输入的处理结果。"""

from io import StringIO

from e01a_boundary import TextSource

from importer.parser import parse


class Unavailable:
    def read(self) -> str:
        raise TimeoutError("读取超时")


def summarize_batch(sources: dict[str, TextSource]) -> list[str]:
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
    }
    print(*summarize_batch(inputs), sep="\n")
