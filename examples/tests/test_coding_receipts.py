from contextlib import closing

import pytest

from coding.receipts.contract import classroom, confirm
from coding.receipts.diagnosis import REVERSED, by_position, compare, explain

EXPECTED = {"A17": "T-1001", "A18": "T-1002"}


@pytest.fixture()
def db():
    with closing(classroom()) as connection:
        yield connection


def batch(*pairs):
    return {"version": 2, "items": [
        {"order_id": order, "ticket_id": ticket} for order, ticket in pairs
    ]}


def test_position_is_not_identity():
    wrong = by_position(["A17", "A18"], ["T-1002", "T-1001"])
    assert set(wrong.values()) == set(EXPECTED.values())
    assert wrong != EXPECTED
    actual = by_position(["A17", "A18", "A19"], ["T-1002", "T-1001", "T-1003"])
    assert compare(actual, {}) == ("待核实", [], [])
    assert compare(actual, EXPECTED) == ("待核实", [], [])
    assert compare(actual, {**EXPECTED, "A19": "T-1003"}) == ("已逐单对照", ["A17", "A18"], ["A19"])


def test_replay_is_order_independent(db):
    assert confirm(db, "alice", "J1", REVERSED) == EXPECTED
    assert confirm(db, "alice", "J1", batch(*EXPECTED.items())) == EXPECTED
    assert db.execute("SELECT count(*) FROM accepted").fetchone() == (1,)


@pytest.mark.parametrize("bad", [
    batch(("A17", "T-1001")),
    batch(("A17", "T-1001"), ("A17", "T-1002")),
    batch(("A17", "T-1001"), ("A18", "T-1001")),
    batch(("A17", "T-1002"), ("A18", "T-1001")),
    batch(("A17", "T-2001"), ("A18", "T-1002")),
    batch(("A17", "T-1001"), ("B01", "T-3001")),
    dict(REVERSED, version="2"),
    dict(REVERSED, owner="alice"),
    dict(REVERSED, receipts=["T-1002", "T-1001"]),
    {"receipts": ["T-1002", "T-1001"]},
    {"receipts": ["T-1001"]},
])
def test_invalid_has_no_effect(db, bad):
    with pytest.raises(ValueError):
        confirm(db, "alice", "J1", bad)
    assert db.execute("SELECT count(*) FROM accepted").fetchone() == (0,)


def test_visibility_before_payload(db):
    with pytest.raises(PermissionError):
        confirm(db, "bob", "J1", REVERSED)
    with pytest.raises(PermissionError):
        confirm(db, "alice", "J3", {})


def test_only_verified_single_can_use_old_shape(db):
    with pytest.raises(ValueError):
        confirm(db, "alice", "J2", {"receipts": ["T-1001"]})
    assert confirm(db, "alice", "J2", {"receipts": ["T-2001"]}) == {"A17": "T-2001"}
    with pytest.raises(ValueError, match="票号归属未经核实"):
        confirm(db, "alice", "J2", {"receipts": ["T-1001"]})
    assert db.execute("SELECT mapping FROM accepted").fetchall() == [('{"A17": "T-2001"}',)]
    assert confirm(db, "alice", "J2", batch(("A17", "T-2001"))) == {"A17": "T-2001"}
    assert db.execute("SELECT count(*) FROM accepted").fetchone() == (1,)


def test_replay_cannot_replace_first_confirmation(db):
    confirm(db, "alice", "J1", REVERSED)
    with db:
        db.execute("UPDATE ledger SET ticket_id='T-9999' WHERE ticket_id='T-1001'")
    with pytest.raises(ValueError, match="已有不同确认"):
        confirm(db, "alice", "J1", batch(("A17", "T-9999"), ("A18", "T-1002")))
    with db:
        db.execute("UPDATE ledger SET ticket_id='T-1001' WHERE ticket_id='T-9999'")
    assert confirm(db, "alice", "J1", REVERSED) == EXPECTED


def test_same_answer_after_index():
    before, after = explain()
    assert before[1] == after[1] == sorted(EXPECTED.items())
