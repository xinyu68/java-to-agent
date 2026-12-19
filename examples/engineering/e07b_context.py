"""进程内并发导入。每个任务保留自己的请求编号，不写入原始文档。"""

import asyncio
import json
import logging
from contextvars import ContextVar

from importer.parser import parse

request_id = ContextVar("request_id", default="-")
logger = logging.getLogger(__name__)


class JsonLine(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        row = {
            "request_id": request_id.get(),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        if record.exc_info:
            row["trace"] = self.formatException(record.exc_info)
        return json.dumps(row, ensure_ascii=False)


async def index(rid: str, text: str) -> None:
    token = request_id.set(rid)
    try:
        await asyncio.sleep(0)
        parse(text)
    except ValueError:
        logger.exception("parse_failed")
    else:
        logger.info("parsed")
    finally:
        request_id.reset(token)


async def main() -> None:
    await asyncio.gather(index("req-A", "# 指南"), index("req-B", "缺标题"))
    logger.info("batch_finished")


if __name__ == "__main__":
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLine())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    asyncio.run(main())
