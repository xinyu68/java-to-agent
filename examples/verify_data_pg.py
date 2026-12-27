"""Windows 的可选 PostgreSQL 验证，只创建临时教学实例。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from data_agent.fixture import ORDERS, REFUNDS, TABLES
from data_agent.query import REFERENCE, Query, compile_query, proposal
from verify_data_agent import EXPECTED


# region role
def setup(con):
    with con.transaction():
        for statement in TABLES:
            con.execute(statement)
        with con.cursor() as cur:
            cur.executemany("INSERT INTO paid_order VALUES(%s,%s,%s,%s)", ORDERS)
            cur.executemany("INSERT INTO refund VALUES(%s,%s,%s,%s,%s)", REFUNDS)
        con.execute("CREATE ROLE report_a NOLOGIN")
        con.execute("GRANT USAGE ON SCHEMA public TO report_a")
        con.execute("GRANT SELECT ON paid_order, refund TO report_a")
        con.execute("ALTER TABLE paid_order ENABLE ROW LEVEL SECURITY")
        con.execute("ALTER TABLE refund ENABLE ROW LEVEL SECURITY")
        con.execute("CREATE POLICY orders_a ON paid_order FOR SELECT TO report_a USING (tenant='A')")
        con.execute("CREATE POLICY refunds_a ON refund FOR SELECT TO report_a USING (tenant='A')")
# endregion role


# region window
WINDOW = """
WITH monthly AS (
    SELECT substring(paid_on, 1, 7) AS month, COUNT(*) AS paid,
           SUM(CASE WHEN EXISTS (
             SELECT 1 FROM refund r WHERE r.tenant=o.tenant AND r.oid=o.oid
             AND r.state='done' AND r.changed_on >= o.paid_on
             AND substring(r.changed_on,1,7)=substring(o.paid_on,1,7)
           ) THEN 1 ELSE 0 END) AS done
    FROM paid_order o GROUP BY substring(paid_on, 1, 7)
)
SELECT month, paid, done, LAG(done) OVER (ORDER BY month) AS previous_done
FROM monthly ORDER BY month
"""
# endregion window


def verify(con):
    with con.transaction():
        con.execute("SET TRANSACTION READ ONLY")
        con.execute("SET LOCAL ROLE report_a")
        con.execute("SET LOCAL statement_timeout = '2s'")
        print(con.execute("SELECT current_user, current_setting('transaction_read_only')").fetchone())
        assert con.execute("SELECT DISTINCT tenant FROM paid_order").fetchall() == [("A",)]
        assert con.execute("SELECT DISTINCT tenant FROM refund").fetchall() == [("A",)]
        assert not con.execute("SELECT oid FROM paid_order WHERE tenant='B'").fetchall()
        for month, expected in EXPECTED.items():
            sql, args = compile_query(Query.model_validate(proposal(month)), "A")
            for template in (sql, REFERENCE):
                actual = con.execute(template.replace("?", "%s"), args).fetchall()
                assert sorted(actual) == expected
        monthly = con.execute(WINDOW).fetchall()
        print(monthly)
        assert monthly == [("2026-01", 4, 1, None), ("2026-02", 4, 2, 1)]
        print("两种查询 × 三个月一致，B 不可见")


def main():
    import pgserver
    import psycopg

    with TemporaryDirectory() as root:
        server = pgserver.get_server(Path(root) / "pg")
        try:
            with psycopg.connect(server.get_uri(), autocommit=True) as con:
                print("PostgreSQL", con.info.server_version)
                setup(con)
                verify(con)
        finally:
            server.cleanup()


if __name__ == "__main__":
    main()
