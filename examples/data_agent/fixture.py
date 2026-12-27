"""经营指标样本。日期使用同一业务时区，按天结算。"""

import sqlite3
from contextlib import closing
from pathlib import Path

# region rows
# 一行代表一次成功支付。不同租户可以出现相同的订单号。
ORDERS = [
    ("A", "01", "东", "2026-01-02"),
    ("A", "02", "东", "2026-01-08"),
    ("A", "03", "东", "2026-01-27"),
    ("A", "04", "西", "2026-01-31"),
    ("A", "05", "东", "2026-02-01"),
    ("A", "06", "东", "2026-02-10"),
    ("A", "07", "西", "2026-02-12"),
    ("A", "08", "西", "2026-02-28"),
    ("B", "06", "西", "2026-02-01"),
]
# 同一笔订单可能出现多次退款，最后一列是本条状态的日期。
REFUNDS = [
    ("A", "r1", "01", "done", "2026-01-04"),
    ("A", "r2", "04", "done", "2026-02-01"),
    ("A", "r3", "05", "done", "2026-02-05"),
    ("A", "r4", "05", "done", "2026-02-06"),
    ("A", "r5", "06", "pending", "2026-02-11"),
    ("A", "r6", "07", "done", "2026-02-20"),
    ("A", "r7", "08", "done", "2026-03-01"),
    ("B", "r8", "06", "done", "2026-02-02"),
]
# endregion rows

# region tables
TABLES = (
    """CREATE TABLE paid_order (
        tenant TEXT NOT NULL, oid TEXT NOT NULL,
        region TEXT NOT NULL, paid_on TEXT NOT NULL,
        PRIMARY KEY (tenant, oid)
    )""",
    """CREATE TABLE refund (
        tenant TEXT NOT NULL, rid TEXT NOT NULL, oid TEXT NOT NULL,
        state TEXT NOT NULL, changed_on TEXT NOT NULL,
        PRIMARY KEY (tenant, rid),
        FOREIGN KEY (tenant, oid) REFERENCES paid_order(tenant, oid)
    )""",
)
# endregion tables


def seed(folder: Path, tenant="A"):
    # 每个授权范围单独生成只读文件。调用者只拿到服务方选定的路径。
    if tenant not in ("A", "B"):
        raise PermissionError("无教学数据")
    db = folder / f"{tenant}.db"
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("PRAGMA foreign_keys=ON")
        for table in TABLES:
            con.execute(table)
        con.executemany("INSERT INTO paid_order VALUES(?,?,?,?)",
                        [r for r in ORDERS if r[0] == tenant])
        con.executemany("INSERT INTO refund VALUES(?,?,?,?,?)",
                        [r for r in REFUNDS if r[0] == tenant])
    return db
