"""用同一批合成订单检查位置错配和查询计划。"""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

SAMPLE = Path(__file__).parent / "java/src/test/resources/j1.json"
REVERSED = json.loads(SAMPLE.read_text("utf8"))


def by_position(orders, tickets):
    """故意保留错误绑定，用于演示相同数量也可能配错。"""
    if len(orders) != len(tickets) or len(set(tickets)) != len(tickets):
        raise ValueError("票数或唯一性错误")
    return dict(zip(orders, tickets, strict=True))


# region compare
def compare(shown, ledger):
    if not ledger or set(shown) != set(ledger):
        return "待核实", [], []
    wrong = [order for order in shown if shown[order] != ledger[order]]
    correct = [order for order in shown if order not in wrong]
    return "已逐单对照", wrong, correct
# endregion compare


def explain():
    """用没有索引的中间表演示索引效果，正式课堂表本身已有主键。"""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE staging(owner TEXT, task TEXT, order_id TEXT, ticket_id TEXT)")
        db.executemany("INSERT INTO staging VALUES (?,?,?,?)", (
            ("alice", f"J{i}", order, f"T-{i * 1000 + n}")
            for i in range(1, 1001) for n, order in enumerate(("A17", "A18"), 1)
        ))
        sql = ("SELECT order_id,ticket_id FROM staging "
               "WHERE owner=? AND task=? ORDER BY order_id")
        values = ("alice", "J1")

        def inspect():
            detail = [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + sql, values)]
            return detail, db.execute(sql, values).fetchall()

        before = inspect()
        db.execute("CREATE INDEX staging_scope ON staging(owner,task,order_id)")
        return before, inspect()
