import sqlite3
from contextlib import closing
from fractions import Fraction

import pytest

from data_agent.fixture import seed
from data_agent.flow import CONFIRMED, QUESTION, analyze, ask
from data_agent.metrics import compare, contribution, describe, rate
from data_agent.query import authorize, proposal, read
from verify_data_agent import EXPECTED


@pytest.fixture()
def db(tmp_path):
    return seed(tmp_path)


@pytest.mark.parametrize("month", EXPECTED)
def test_two_sql_forms(db, month):
    rows = read(db, proposal(month))
    assert rows == read(db, proposal(month), reference=True) == EXPECTED[month]


def test_month_end_and_duplicate_receipts(db):
    old = read(db, proposal("2026-01"))
    new = read(db, proposal())
    assert rate(old) == Fraction(1, 4)
    assert rate(new) == Fraction(1, 2)
    assert contribution(old, new) == {"东": 0, "西": Fraction(1, 4)}
    assert compare(old, new).endswith("原因待核实。")
    assert describe([]) == "无支付，比例不可计算"
    assert rate([]) is None
    assert compare([], new) == "缺少可比的支付样本"
    assert contribution([("东", 2, 1)], [("西", 3, 1)]) == {
        "东": Fraction(-1, 2), "西": Fraction(1, 3)
    }


def test_isolated_file(db, tmp_path):
    assert read(db, proposal(), tenant="B") == []
    other = seed(tmp_path, "B")
    assert read(other, proposal(), tenant="B") == [("西", 1, 1)]
    assert read(other, proposal()) == []
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
        assert con.execute("SELECT DISTINCT tenant FROM refund").fetchall() == [("A",)]
        con.set_authorizer(authorize)
        with pytest.raises(sqlite3.DatabaseError):
            con.execute("CREATE TABLE scratch(n INTEGER)")
        with pytest.raises(sqlite3.DatabaseError):
            con.execute("SELECT name FROM sqlite_master")


def test_confirm_before_read(db):
    assert ask(db, QUESTION)["trace"] == ["clarify"]
    assert ask(db, CONFIRMED)["message"] == "2/4 = 50.0%"
    assert ask(db, "换成按实退金额")["status"] == "clarify"


@pytest.mark.parametrize("change", [
    {"sql": "SELECT 1"}, {"tenant": "B"}, {"month": "2026-04"},
    {"metric": "amount"}, {"group": "owner"}, {"limit": 200},
])
def test_denied_without_db(tmp_path, change):
    path = tmp_path / "not_created.db"
    result = analyze(path, proposal() | change)
    assert result["trace"] == ["rejected"] and "rows" not in result
    assert not path.exists()


@pytest.mark.parametrize("options", [{"limit": 1}, {"timeout_ms": 0}, {"limit": -1}])
def test_no_partial_answers(db, options):
    result = analyze(db, proposal(), **options)
    assert result["trace"] == ["validated", "stop"]
    assert "rows" not in result


def test_allow_one_controlled_retry(db):
    result = analyze(db, proposal(), stale=True)
    assert result["trace"] == ["validated", "old_column", "repair", "read", "report"]
    assert result["rows"] == EXPECTED["2026-02"]
    assert analyze(db, proposal(), stale=True, limit=1)["trace"][-1] == "stop"
