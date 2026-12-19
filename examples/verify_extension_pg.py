"""使用 production/requirements.txt 提供的本机 Windows PostgreSQL 教学环境。"""

import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import try_async_orm
import try_migrations
from verify_extension import verify


def exercise_stack(target: str, redis_url: str | None = None):
    # 只在这次实验的新库上运行，三个实验各自使用不同租户。
    asyncio.run(try_migrations.exercise(target))
    asyncio.run(try_async_orm.exercise(target))
    verify(target, redis_url)


def main():
    import pgserver

    if sys.platform == "win32":
        # Python 3.12 下 psycopg 异步连接要求 Selector，TestClient 也在此进程中启动。
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    with TemporaryDirectory() as folder:
        server = pgserver.get_server(Path(folder) / "pg")
        try:
            target = "postgresql+psycopg://" + server.get_uri().split("://", 1)[1]
            exercise_stack(target)
            print("PostgreSQL 临时库验收通过")
        finally:
            server.cleanup()


if __name__ == "__main__":
    main()
