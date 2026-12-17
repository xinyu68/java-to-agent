"""可选实验。使用本机一次性的 PostgreSQL 进程，目录随运行结束清理。"""
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from rag.bench import report
from rag.cases import CASES, CUT
from rag.neural import Models
from rag.postgres import nearest, prepare, test_indexes


def verify():
    import pgserver
    import psycopg

    models = Models()
    with TemporaryDirectory() as folder:
        server = pgserver.get_server(Path(folder))
        try:
            with psycopg.connect(server.get_uri()) as conn:
                prepare(conn, models)
                print(conn.execute("SELECT current_setting('server_version'), extversion "
                                   "FROM pg_extension WHERE extname='vector'").fetchone())
                pg_report = report(models, partial(nearest, conn))
                print(pg_report["metrics"])
                query = models.encode([CASES[2][0]], query=True)[0]
                assert set(nearest(conn, query, 12, "bob")) == {"B1"}
                current = nearest(conn, query, 12, day=CUT)
                assert "V2" in current and "A1" not in current
                print("exact", list(nearest(conn, query, 3)))
                test_indexes(conn, query)
        finally:
            server.cleanup()


if __name__ == "__main__":
    verify()
