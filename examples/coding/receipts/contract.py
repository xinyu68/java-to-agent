"""课堂契约。待审清单与已开票账本由服务端取得，回调只携带待核实的证据。"""
import json
import sqlite3
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Ticket = Annotated[str, Field(pattern=r"^T-[0-9A-Za-z-]+$", max_length=90)]
Order = Annotated[str, Field(pattern=r"^[A-Z][0-9]{2}$")]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Pair(Strict):
    order_id: Order
    ticket_id: Ticket


class Batch(Strict):
    version: int = Field(ge=2, le=2)
    items: list[Pair] = Field(min_length=1, max_length=8)


class Single(Strict):
    receipts: list[Ticket] = Field(min_length=1, max_length=1)


def classroom():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE reviews(
          owner TEXT, task TEXT, order_id TEXT,
          PRIMARY KEY(owner, task, order_id));
        CREATE TABLE ledger(
          owner TEXT, task TEXT, order_id TEXT, ticket_id TEXT UNIQUE NOT NULL,
          PRIMARY KEY(owner, task, order_id));
        CREATE TABLE accepted(
          owner TEXT, task TEXT, mapping TEXT NOT NULL,
          PRIMARY KEY(owner, task));
    """)
    rows = [
        ("alice", "J1", "A17", "T-1001"),
        ("alice", "J1", "A18", "T-1002"),
        ("alice", "J2", "A17", "T-2001"),
        ("bob", "J3", "B01", "T-3001"),
    ]
    with db:
        db.executemany("INSERT INTO reviews VALUES (?,?,?)", [r[:3] for r in rows])
        db.executemany("INSERT INTO ledger VALUES (?,?,?,?)", rows)
    return db


def normalize(raw, expected):
    if set(raw) == {"receipts"} and len(expected) == 1:
        ticket, = Single.model_validate(raw).receipts
        return {next(iter(expected)): ticket}
    items = Batch.model_validate(raw).items
    pairs = {r.order_id: r.ticket_id for r in items}
    if len(pairs) != len(items) or len(set(pairs.values())) != len(items):
        raise ValueError("重复订单或票号")
    if pairs.keys() != expected:
        raise ValueError("与待审清单不符")
    return pairs


def confirm(db, owner: str, task: str, raw: dict):
    """在独立课堂库核对证据并记录一次确认，重复调用不重开工单。"""
    scope = (owner, task)
    with db:
        expected = {row[0] for row in db.execute(
            "SELECT order_id FROM reviews WHERE owner=? AND task=?", scope)}
        if not expected:
            raise PermissionError("任务不可见")
        if not isinstance(raw, dict):
            raise ValueError("回执必须是对象")
        pairs = normalize(raw, expected)
        verified = dict(db.execute(
            "SELECT order_id, ticket_id FROM ledger WHERE owner=? AND task=?", scope))
        if pairs != verified:
            raise ValueError("票号归属未经核实")
        canonical = json.dumps(pairs, sort_keys=True)
        db.execute("INSERT INTO accepted VALUES (?,?,?) ON CONFLICT(owner,task) DO NOTHING",
                   (*scope, canonical))
        saved, = db.execute("SELECT mapping FROM accepted WHERE owner=? AND task=?",
                            scope).fetchone()
        if saved != canonical:
            raise ValueError("已有不同确认")
        return json.loads(saved)
