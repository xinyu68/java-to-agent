import pytest

from reconcile import ledger
from reconcile.intake import Selection, inspect
from verify_reconcile_cases import report, score


def test_read_only_form(tmp_path):
    db = tmp_path / "db"
    ledger.seed(db)
    first, row = inspect(db, Selection(), orders=("REC-019",))
    assert first.evidence == ("TX-019-A", "TX-019-B", "BZ-019")
    other, again = inspect(db, first, same=True)
    assert first.task != other.task and again["status"] == row["status"]
    for invalid in (dict(same=True, orders=("REC-022",)), dict(orders=(" ",)), {}):
        assert inspect(db, first, **invalid)[0] == Selection()
    assert inspect(db, Selection(), same=True)[1]["status"] == "clarify"


def test_fair_comparison():
    result = report()
    assert result["live"] is None
    for key, count in (("intake", 6), ("investigation", 4), ("approval", 2), ("feedback", 3)):
        assert result[key]["passed"] == result[key]["total"] == count
    assert len(result["routes"]) == 6
    for row in result["routes"]:
        assert row["passed"] == row["total"] == 6 and row["ledger_reads"] == 6
        assert row["actions"] == (12 if row["mode"] == "workflow" else 11)
        assert all(case["model_attempts"] == 0 for case in row["cases"])
    assert all(case["expected"] != case["detail"]["legacy"]
               for case in result["feedback"]["cases"])


def test_missing_and_duplicate():
    for rows in ([], [{"id": "I1", "ok": True}] * 2):
        with pytest.raises(ValueError):
            score(rows, ["I1"])
