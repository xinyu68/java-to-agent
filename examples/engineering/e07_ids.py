import asyncio
import json
import logging
from contextvars import ContextVar
from io import StringIO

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
            row["error"] = type(record.exc_info[1]).__name__
        return json.dumps(row)


async def index(rid: str, text: str) -> None:
    token = request_id.set(rid)
    try:
        await asyncio.sleep(0)
        first = text.partition("\n")[0]
        if not first.startswith("# ") or not first[2:].strip():
            raise ValueError("首行需要一级标题")
    except ValueError:
        logger.exception("parse_failed")
    else:
        logger.info("parsed")
    finally:
        request_id.reset(token)


async def main() -> None:
    await asyncio.gather(index("req-A", "# 指南"), index("req-B", "缺标题"))
    print("父任务", request_id.get())

    token = request_id.set("outer")
    try:
        await index("nested-A", "# 指南")
        print("成功后", request_id.get())
        await index("nested-B", "缺标题")
        print("失败后", request_id.get())
    finally:
        request_id.reset(token)
    print("退出外层后", request_id.get())


if __name__ == "__main__":
    buffer = StringIO()
    handler = logging.StreamHandler(buffer)
    handler.setFormatter(JsonLine())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    asyncio.run(main())
    for line in sorted(buffer.getvalue().splitlines()):
        print(line)
