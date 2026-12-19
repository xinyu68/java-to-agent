"""同一数据库文件，两次独立借用。临时目录退出自动清理。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import TimeoutError


def verify():
    with TemporaryDirectory() as directory:
        url = URL.create("sqlite", database=str(Path(directory) / "demo.db"))
        # region pool
        engine = create_engine(url, pool_size=1, max_overflow=0, pool_timeout=0.05)
        try:
            with engine.begin() as db:
                db.execute(text("CREATE TABLE logs (id INTEGER PRIMARY KEY)"))
            try:
                with engine.begin() as first:
                    first.execute(text("INSERT INTO logs VALUES (7)"))
                    with engine.connect():
                        raise AssertionError("不应借到第二条连接")
            except TimeoutError:
                print("timeout", engine.pool.checkedout())
            with engine.connect() as db:
                count = db.scalar(text("SELECT count(*) FROM logs"))
                print("after rollback", count)
                assert count == 0
        finally:
            engine.dispose()
        # endregion pool


if __name__ == "__main__":
    verify()
