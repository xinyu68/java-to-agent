"""对教学数据做临时表实验。仅在实验数据库中运行。"""
import json

from .cases import DAY, DOCS


def prepare(conn, models):
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute("""
        CREATE TEMP TABLE handbook_parts (
          key text PRIMARY KEY, owner text NOT NULL,
          since date NOT NULL, until_date date, embedding vector(512)
        ) ON COMMIT DROP
    """)
    vectors = models.encode([c.text for c in DOCS])
    for c, vec in zip(DOCS, vectors, strict=True):
        conn.execute(
            "INSERT INTO handbook_parts VALUES (%s,%s,%s,%s,%s::vector)",
            (c.key, c.owner, c.since, c.until, json.dumps(vec.tolist())),
        )


def nearest(conn, q, k, owner="alice", day=DAY):
    vector = json.dumps(q.tolist())
    rows = conn.execute("""
        SELECT key, 1 - (embedding <=> %s::vector) AS score
        FROM handbook_parts
        WHERE owner = %s AND since <= %s AND (until_date IS NULL OR %s < until_date)
        ORDER BY embedding <=> %s::vector, key LIMIT %s
    """, (vector, owner, day, day, vector, k))
    return dict(rows.fetchall())


def test_indexes(conn, q):
    # 强制选择索引只为观察执行计划。本例太小，默认计划可能选择顺序扫描。
    conn.execute("ANALYZE handbook_parts")
    conn.execute("SET LOCAL enable_seqscan = off")
    statements = {
        "hnsw": "CREATE INDEX lab_h ON handbook_parts USING hnsw (embedding vector_cosine_ops)",
        "ivfflat": ("CREATE INDEX lab_i ON handbook_parts USING ivfflat "
                    "(embedding vector_cosine_ops) WITH (lists = 2)"),
    }
    sql = """
        SELECT key FROM handbook_parts
        WHERE owner = %s AND since <= %s AND (until_date IS NULL OR %s < until_date)
        ORDER BY embedding <=> %s::vector LIMIT 3
    """
    args = ("alice", DAY, DAY, json.dumps(q.tolist()))
    for method, statement in statements.items():
        with conn.transaction(force_rollback=True):
            conn.execute(statement)
            plan = conn.execute("EXPLAIN " + sql, args).fetchall()
            print(method, conn.execute(sql, args).fetchall(), plan[1][0].strip())
