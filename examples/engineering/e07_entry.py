import logging
import sys

logger = logging.getLogger(__name__)


def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


def ingest(batch: str, files: dict[str, str]) -> int:
    count = 0
    for name, text in files.items():
        try:
            title, _ = parse(text)
        except ValueError:
            logger.exception("批次=%s 文件=%s 解析失败", batch, name)
        else:
            logger.info("批次=%s 文件=%s 标题长度=%s", batch, name, len(title))
            count += 1
    return count


class Brief(logging.Formatter):
    def formatException(self, info):
        return type(info[1]).__name__


if __name__ == "__main__":
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(Brief("%(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    files = {"a.md": "# 日志", "b.md": "无标题"}
    print("成功数", ingest("A17", files))
    logger.setLevel(logging.WARNING)
    print("成功数", ingest("A18", files | {"c.md": "# 配置"}))
