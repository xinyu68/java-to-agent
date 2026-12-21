import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from try_harness import cancel, publish, reserve, seed, snapshot, worker


def test_interrupted_read(tmp_path):
    path = tmp_path / "run.db"
    seed(path)
    worker(path, True)
    assert snapshot(path) == (3, 3, "open", {"query_order": "普通"})
    worker(path)
    assert snapshot(path)[:3] == (9, 0, "review")
    assert snapshot(path)[3]["search_rules"]["id"] == "A1"
    assert not cancel(path)


def test_cancel_during_read(tmp_path):
    path = tmp_path / "run.db"
    seed(path)
    token = reserve(path, 0)
    assert cancel(path)
    with pytest.raises(RuntimeError, match="迟到"):
        publish(path, token, {"query_order": "普通"})
    assert snapshot(path) == (2, 4, "cancelled", {})


def test_budget_and_migration(tmp_path):
    path = tmp_path / "run.db"
    seed(path, 4)
    worker(path, True)
    worker(path)
    assert snapshot(path)[:3] == (7, 0, "open")
    with pytest.raises(RuntimeError):
        reserve(path, 7)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE job SET version='changed', left_reads=1")
    with pytest.raises(RuntimeError):
        reserve(path, 7)


def test_same_revision_once(tmp_path):
    path = tmp_path / "run.db"
    seed(path)

    def attempt(_):
        try:
            return reserve(path, 0)
        except RuntimeError:
            return 0

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [0, 1]
    assert snapshot(path)[:2] == (1, 4)
