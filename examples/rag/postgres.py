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


# region plans
def test_indexes(conn, q):
    # 降低顺序扫描的优先级，仅供观察。本例太小，默认计划可能选择顺序扫描。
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
    exact = set(nearest(conn, q, 3))
    for method, statement in statements.items():
        with conn.transaction(force_rollback=True):
            conn.execute(statement)
            plan = conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, args).fetchall()
            found = [row[0] for row in conn.execute(sql, args)]
            print(method, found, f"{len(exact.intersection(found))}/{len(exact)}")
            for line, in plan:
                print(line if len(line) <= 180 else line[:180] + "…")
# endregion plans
