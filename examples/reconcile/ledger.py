"""同一天、同币种、每侧预期一笔。这里的所有编号和金额都是合成数据。"""

import csv
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from io import StringIO

FIELDS = ["order_id", "side", "tx_id", "cents", "occurred", "visible"]
DEMO_CSV = """order_id,side,tx_id,cents,occurred,visible
REC-017,account,TX-10086,10000,10:00,10:00
REC-017,business,BZ-017,10000,10:01,10:12
REC-018,account,TX-018,10000,10:00,10:00
REC-018,business,BZ-018,9000,10:01,10:01
REC-019,account,TX-019-A,5000,10:00,10:00
REC-019,account,TX-019-B,5000,10:01,10:01
REC-019,business,BZ-019,10000,10:02,10:02
REC-020,account,TX-020,8000,10:00,10:00
REC-021,business,BZ-021,3000,10:00,10:00
REC-022,account,TX-022,1200,09:30,09:30
REC-022,business,BZ-022,1200,09:31,09:31
REC-023,account,TX-023,5600,10:18,10:18
"""

# region table
TABLE = """
CREATE TABLE IF NOT EXISTS rec_entries (
    tenant TEXT NOT NULL,
    order_id TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('account', 'business')),
    tx_id TEXT NOT NULL,
    cents INTEGER NOT NULL CHECK (cents BETWEEN 1 AND 1000000000),
    occurred TEXT NOT NULL,
    visible TEXT NOT NULL CHECK (visible >= occurred),
    PRIMARY KEY (tenant, tx_id)
)
"""
# endregion table


def minute(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("时间需为同日 HH:MM，例如 09:05")
    return int(value[:2]) * 60 + int(value[3:])


def clock(value: int) -> str:
    hour, mins = divmod(value, 60)
    return ("次日 " if hour >= 24 else "") + f"{hour % 24:02}:{mins:02}"


def _entry(values):
    if len(values) != len(FIELDS):
        raise ValueError("流水需要六列")
    order, side, tx, cents, occurred, visible = values
    if not all(re.fullmatch("[A-Z0-9][A-Z0-9_-]{0,39}", key) for key in (order, tx)):
        raise ValueError("编号限大写字母、数字、下划线和短横线，首位为字母或数字，最长 40")
    if side not in ("account", "business"):
        raise ValueError("side 应为 account 或 business")
    if not re.fullmatch("[0-9]{1,10}", cents) or not 1 <= int(cents) <= 10**9:
        raise ValueError("cents 应为 1 至 1000000000 的整数分")
    if minute(visible) < minute(occurred):
        raise ValueError("可见时间不能早于发生时间")
    return order, side, tx, int(cents), occurred, visible


# region parse
def parse_csv(text):
    reader = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    try:
        if next(reader, None) != FIELDS:
            raise ValueError("首行应为 " + ",".join(FIELDS))
        entries = []
        for row in reader:
            if len(entries) >= 5000:
                raise ValueError("每批上限 5000 条")
            entries.append(_entry(row))
        if not entries:
            raise ValueError("请提供至少一条流水")
        return entries
    except (ValueError, csv.Error) as exc:
        raise ValueError(f"第 {reader.line_num} 行附近，{exc}") from exc


# endregion parse


# region import
def import_csv(db, text, tenant="demo-a"):
    entries = parse_csv(text)
    inserted = 0
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute(TABLE)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS rec_lookup ON rec_entries(tenant, order_id, visible)"
        )
        conn.execute("BEGIN IMMEDIATE")
        for record in entries:
            old = conn.execute(
                "SELECT order_id, side, tx_id, cents, occurred, visible FROM rec_entries "
                "WHERE tenant=? AND tx_id=?",
                (tenant, record[2]),
            ).fetchone()
            if old is None:
                conn.execute("INSERT INTO rec_entries VALUES (?,?,?,?,?,?,?)", (tenant, *record))
                inserted += 1
            elif old != record:
                raise ValueError(f"流水号 {record[2]} 已有不同内容，整批回滚")
    return {"inserted": inserted, "duplicates": len(entries) - inserted}


# endregion import


def seed(db):
    import_csv(db, DEMO_CSV)
    import_csv(
        db,
        ",".join(FIELDS) + "\nREC-099,account,TX-10086,7200,10:00,10:00",
        "demo-b",
    )


# region rows
def rows(db, order_id, at, tenant="demo-a"):
    minute(at)
    sql = """
        SELECT order_id,side,tx_id,cents,occurred,visible FROM rec_entries
        WHERE tenant=? AND visible<=?
    """
    args = [tenant, at]
    if order_id is not None:
        sql += " AND order_id=?"
        args.append(order_id)
    with closing(sqlite3.connect(db)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql + " ORDER BY occurred,tx_id", args)]


# endregion rows


# region compare
def compare(order_id, at, entries, *, timeout=False, grace=15):
    now = minute(at)
    unique = {}
    for row in entries:
        if row["order_id"] != order_id:
            raise ValueError("流水不属于目标订单")
        if minute(row["visible"]) > now or (timeout and row["side"] == "business"):
            continue
        if unique.setdefault(row["tx_id"], row) != row:
            raise ValueError("同号流水内容冲突")
    account = [r for r in unique.values() if r["side"] == "account"]
    business = [r for r in unique.values() if r["side"] == "business"]
    left = sum(r["cents"] for r in account)
    right = sum(r["cents"] for r in business)
    retry = None
    if timeout:
        status = "unknown"
    elif not unique:
        status = "not_found"
    elif len(account) > 1 or len(business) > 1:
        status = "duplicate"
    elif not account:
        status = "business_only"
    elif not business:
        deadline = minute(account[0]["occurred"]) + grace
        status = "wait" if now < deadline else "missing"
        if status == "wait":
            retry = clock(deadline)
    else:
        status = "matched" if left == right else "amount"
    return {
        "order_id": order_id,
        "at": at,
        "status": status,
        "account_cents": left,
        "business_cents": None if timeout else right,
        "diff_cents": None if timeout else left - right,
        "proof": list(unique),
        "retry_at": retry,
        "review": status in {"amount", "duplicate", "business_only", "missing", "unknown"},
    }


# endregion compare


def check(db, order_id, at, tenant="demo-a", *, timeout=False, grace=15):
    return compare(order_id, at, rows(db, order_id, at, tenant), timeout=timeout, grace=grace)


# region batch
def batch(db, at, tenant="demo-a", *, grace=15):
    groups = defaultdict(list)
    for row in rows(db, None, at, tenant):
        groups[row["order_id"]].append(row)
    return [compare(key, at, groups[key], grace=grace) for key in sorted(groups)]


# endregion batch
