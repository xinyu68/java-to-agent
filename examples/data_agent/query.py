"""经校验的查询意图，不接收 SQL 字符串或用户提供的数据库地址。"""

import sqlite3
from contextlib import closing
from time import monotonic
from typing import Literal

from pydantic import BaseModel, ConfigDict


# region intent
class Query(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    metric: Literal["refunded_order_share"]
    month: Literal["2026-01", "2026-02", "2026-03"]
    group: Literal["region"]


WINDOWS = {
    "2026-01": ("2026-01-01", "2026-02-01"),
    "2026-02": ("2026-02-01", "2026-03-01"),
    "2026-03": ("2026-03-01", "2026-04-01"),
}
# endregion intent


def proposal(month="2026-02"):
    return {"metric": "refunded_order_share", "month": month, "group": "region"}


# region compile
SQL = """
SELECT o.region, COUNT(*) AS paid,
       SUM(CASE WHEN EXISTS (
           SELECT 1 FROM refund AS r
           WHERE r.tenant = o.tenant AND r.oid = o.oid AND r.state = 'done'
             AND r.changed_on >= o.paid_on AND r.changed_on < ?
       ) THEN 1 ELSE 0 END) AS refunded
FROM paid_order AS o
WHERE o.tenant = ? AND o.paid_on >= ? AND o.paid_on < ?
GROUP BY o.region
ORDER BY o.region
LIMIT ?
"""


def compile_query(plan, tenant, limit=4):
    if tenant not in ("A", "B") or type(limit) is not int or not 1 <= limit <= 4:
        raise PermissionError("范围或行数不允许")
    start, end = WINDOWS[plan.month]
    return SQL, (end, tenant, start, end, limit + 1)
# endregion compile


# region independent
REFERENCE = """
WITH flags AS (
    SELECT o.region, o.oid,
           MAX(CASE WHEN r.state = 'done' AND r.changed_on >= o.paid_on
                    AND r.changed_on < ? THEN 1 ELSE 0 END) AS has_refund
    FROM paid_order o LEFT JOIN refund r ON r.tenant = o.tenant AND r.oid = o.oid
    WHERE o.tenant = ? AND o.paid_on >= ? AND o.paid_on < ?
    GROUP BY o.region, o.oid
)
SELECT region, COUNT(*), SUM(has_refund) FROM flags
GROUP BY region ORDER BY region LIMIT ?
"""
# endregion independent

# region guard
def authorize(action, source, column, database, view):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and database == "main" and source in ("paid_order", "refund"):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and column in ("count", "sum", "max"):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def read(db, raw, *, tenant="A", limit=4, timeout_ms=500, reference=False, stale=False):
    plan = Query.model_validate(raw)
    sql, args = compile_query(plan, tenant, limit)
    if reference:
        sql = REFERENCE
    if stale:  # 仅在测试夹具中模拟旧模板。用户不能传入 SQL 或列名。
        sql = sql.replace("o.region", "o.region_name")
    deadline = monotonic() + timeout_ms / 1000
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.set_authorizer(authorize)
        con.set_progress_handler(lambda: int(monotonic() >= deadline), 10)
        try:
            rows = con.execute(sql, args).fetchall()
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_INTERRUPT:
                raise TimeoutError("查询超时，未出报告") from exc
            raise
    if len(rows) > limit:
        raise OverflowError("结果超过行数上限，不能拿截断数据计算")
    return rows
# endregion guard
