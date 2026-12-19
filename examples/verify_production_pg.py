"""可选的本机 PostgreSQL 练习。使用 pgserver 的独立临时目录。"""
from pathlib import Path
from tempfile import TemporaryDirectory

from verify_production import verify


def main():
    import pgserver

    with TemporaryDirectory() as directory:
        db = pgserver.get_server(Path(directory) / "pg")
        try:
            url = db.get_uri()
            verify("postgresql+psycopg://" + url.split("://", 1)[1])
            print("PostgreSQL 接管与审批通过")
        finally:
            db.cleanup()


if __name__ == "__main__":
    main()
