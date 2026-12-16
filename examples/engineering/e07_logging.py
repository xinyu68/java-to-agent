import logging

from importer.parser import parse

logger = logging.getLogger(__name__)


def ingest(batch: str, files: dict[str, str]) -> int:
    count = 0
    for name, text in files.items():
        try:
            title, _ = parse(text)
        except ValueError:
            logger.exception("批次=%s 文件=%s 解析失败", batch, name)
            continue
        logger.info("批次=%s 文件=%s 标题=%s", batch, name, title)
        count += 1
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    print(ingest("A17", {"a.md": "# 日志", "b.md": "无标题"}))
