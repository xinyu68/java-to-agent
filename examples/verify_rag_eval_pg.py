"""100 道冻结题。用本机临时 PostgreSQL 复验持久化、权限、版本切换与召回。"""
import json
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from rag.core import bm25, fuse, ordered
from rag.neural import Models
from rag_eval import DAY, DOCS, evaluate, lexical, summarize


def load(conn, models):
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute("""
        CREATE TABLE chunks_v1 (
            owner text, id text, starts date NOT NULL, ends date, vec vector(512) NOT NULL,
            PRIMARY KEY (owner, id)
        )
    """)
    for start in range(0, len(DOCS), 16):
        batch = DOCS[start:start + 16]
        vectors = models.encode([d.text for d in batch])
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunks_v1 VALUES (%s,%s,%s,%s,%s::vector)",
                [(d.owner, d.key, d.since, d.until, json.dumps(v.tolist()))
                 for d, v in zip(batch, vectors, strict=True)],
            )
    conn.execute("CREATE VIEW current_chunks AS SELECT * FROM chunks_v1")


# region switch
def activate(conn):
    # 本例是等值复制，两个版本应含有完全相同的行。
    mismatch = conn.execute("""
        (SELECT * FROM chunks_v1 EXCEPT SELECT * FROM chunks_v2)
        UNION ALL
        (SELECT * FROM chunks_v2 EXCEPT SELECT * FROM chunks_v1)
        LIMIT 1
    """).fetchone()
    if mismatch:
        raise ValueError("两版清单不一致")
    conn.execute("CREATE OR REPLACE VIEW current_chunks AS SELECT * FROM chunks_v2")


def switch(conn):
    conn.execute("CREATE TABLE chunks_v2 (LIKE chunks_v1 INCLUDING ALL)")
    conn.execute("INSERT INTO chunks_v2 SELECT * FROM chunks_v1")
    with conn.transaction(force_rollback=True):
        conn.execute("DELETE FROM chunks_v2 WHERE owner = 'alice'")
        conn.execute("CREATE OR REPLACE VIEW current_chunks AS SELECT * FROM chunks_v2")
        assert conn.execute("SELECT count(*) FROM current_chunks WHERE owner='alice'").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM current_chunks").fetchone()[0] == len(DOCS)
    try:
        with conn.transaction():
            conn.execute("""
                INSERT INTO chunks_v2
                SELECT owner, 'stale', starts, ends, vec FROM chunks_v1 WHERE owner='bob' LIMIT 1
            """)
            activate(conn)
    except ValueError:
        view = conn.execute("SELECT pg_get_viewdef('current_chunks'::regclass)").fetchone()[0]
        assert "chunks_v1" in view
        assert not conn.execute("SELECT 1 FROM chunks_v2 WHERE id='stale'").fetchone()
        print("多余片段已回滚，仍读 v1")
    else:
        raise AssertionError("多出旧片段时不应通过校验")
    for owner in ("alice", "bob"):
        counts = conn.execute("""
            SELECT (SELECT count(*) FROM chunks_v1 WHERE owner=%s),
                   (SELECT count(*) FROM chunks_v2 WHERE owner=%s)
        """, (owner, owner)).fetchone()
        assert counts[0] == counts[1] > 0
    activate(conn)
# endregion switch


# region query
def nearest(conn, vec, k):
    rows = conn.execute("""
        SELECT id FROM current_chunks
         WHERE owner = %s AND starts <= %s AND (ends IS NULL OR %s < ends)
         ORDER BY vec <=> %s::vector, id LIMIT %s
    """, ("alice", DAY, DAY, vec, k))
    return [row[0] for row in rows]
# endregion query


def compare(conn, models, folder):
    @lru_cache(maxsize=128)
    def encode(query):
        return json.dumps(models.encode([query], query=True)[0].tolist())

    def dense(query, records, k):
        return nearest(conn, encode(query), k)

    def hybrid(query, records, k):
        lexical_ids = ordered(bm25(query, records), 10)
        dense_ids = dense(query, records, 10)
        return ordered(fuse(lexical_ids, dense_ids), k)

    for name, search in [("bm25", lexical), ("pg", dense), ("rrf", hybrid)]:
        rows = evaluate(search, rewrite=True)
        (folder / f"{name}.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
        for split in ("dev", "check"):
            part = [r for r in rows if r["split"] == split]
            summary = summarize(part)
            print(name, split, {key: summary[key] for key in
                                ("n", "recall", "complete", "evidence", "correct", "refusal", "passed")})
        print("失败", [r["id"] for r in rows if not r["passed"]])


def verify():
    import pgserver
    import psycopg

    models = Models()
    reports = Path(mkdtemp(prefix="rag-pg-reports-"))
    with TemporaryDirectory() as folder:
        server = pgserver.get_server(Path(folder))
        try:
            with psycopg.connect(server.get_uri()) as conn:
                load(conn, models)
            with psycopg.connect(server.get_uri()) as conn:
                switch(conn)
            with psycopg.connect(server.get_uri()) as conn:
                print("持久化切换", conn.execute(
                    "SELECT tableoid::regclass::text, count(*) FROM chunks_v2 GROUP BY 1"
                ).fetchall())
                assert "chunks_v2" in conn.execute(
                    "SELECT pg_get_viewdef('current_chunks'::regclass)"
                ).fetchone()[0]
                compare(conn, models, reports)
        finally:
            server.cleanup()
    print("合成评测记录", reports)


if __name__ == "__main__":
    verify()
