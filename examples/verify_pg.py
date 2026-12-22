"""可选实验。使用本机一次性的 PostgreSQL 进程，目录随运行结束清理。"""
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from rag.bench import report
from rag.cases import CASES, CUT
from rag.neural import Models
from rag.postgres import nearest, prepare, test_indexes


# region transaction
def check_tables(uri):
    import psycopg

    with psycopg.connect(uri) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute("CREATE TEMP TABLE trial (id text, owner text, v vector(2)) ON COMMIT DROP")
        conn.execute("INSERT INTO trial VALUES ('A','alice','[1,0]'), ('C','bob','[1,0]')")
        query = "SELECT id FROM trial WHERE owner=%s ORDER BY v <=> %s::vector, id LIMIT 2"
        assert conn.execute(query, ("alice", "[1,0]")).fetchall() == [("A",)]
        conn.execute("CREATE TABLE saved AS SELECT * FROM trial")
        conn.commit()
        try:
            conn.execute(query, ("alice", "[1,0]"))
        except psycopg.errors.UndefinedTable as exc:
            print("临时表", exc.sqlstate)
            conn.rollback()
        else:
            raise AssertionError("临时表应在提交后删除")
    with psycopg.connect(uri) as other:
        rows = other.execute("SELECT id FROM saved WHERE owner=%s", ("alice",)).fetchall()
        print("普通表", rows)
        assert rows == [("A",)]
# endregion transaction


def verify():
    import pgserver
    import psycopg

    with TemporaryDirectory() as folder:
        server = pgserver.get_server(Path(folder))
        try:
            check_tables(server.get_uri())
            models = Models()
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
