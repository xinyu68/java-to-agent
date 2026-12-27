from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from reconcile import ledger, rules
from reconcile.boundaries import instant, settled_net, visibility


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.delenv("RECONCILE_PG_DSN", raising=False)
    db = tmp_path / "demo.db"
    ledger.seed(db)
    return db


HEAD = ",".join(ledger.FIELDS) + "\n"
ROW = "REC-111,account,TX-111,5200,10:00,10:01"


def test_visible_time_tenant_and_cutoff(db):
    ledger.seed(db)
    assert len(ledger.rows(db, None, "10:20")) == 12
    assert ledger.rows(db, "REC-099", "10:20") == []
    assert ledger.check(db, "REC-099", "10:20")["status"] == "not_found"
    assert ledger.check(db, "REC-099", "10:20", tenant="demo-b", grace=30)["status"] == "wait"
    assert ledger.check(db, "REC-017", "10:11")["proof"] == ["TX-10086"]
    assert ledger.check(db, "REC-017", "10:12")["proof"] == ["TX-10086", "BZ-017"]
    assert ledger.check(db, "REC-020", "10:14")["retry_at"] == "10:15"
    assert ledger.check(db, "REC-020", "10:15")["status"] == "missing"
    assert ledger.check(db, "REC-020", "10:15", grace=30)["status"] == "wait"
    assert ledger.clock(1443) == "次日 00:03"


def test_midnight_and_refund_replays():
    start, seen = "2026-03-01T23:59:00Z", "2026-03-02T00:02:00Z"
    deadline = instant("2026-03-02T00:14:00Z")
    assert visibility(start, seen, "2026-03-02T00:01:00Z") == (False, deadline)
    assert visibility(start, seen, seen) == (True, deadline)
    with pytest.raises(ValueError):
        instant("00:01")
    with pytest.raises(ValueError):
        visibility(seen, start, seen)
    events = [("A", 2000, "done"), ("A", 2000, "done"), ("B", 500, "pending")]
    assert settled_net(10000, events) == 8000
    assert settled_net(10000, events + [("C", 1500, "done")]) == 6500
    for extra in [("A", 2500, "done"), ("B", 500, "done"), ("C", 9000, "done")]:
        with pytest.raises(ValueError):
            settled_net(10000, events + [extra])


def test_delivery_after_deadline(db):
    entry = "REC-020,business,BZ-020,8000,10:03,10:17"
    assert ledger.import_csv(db, HEAD + entry)["inserted"] == 1
    for _ in range(2):
        assert ledger.import_csv(db, HEAD + entry) == {"inserted": 0, "duplicates": 1}
    with pytest.raises(ValueError, match="整批回滚"):
        ledger.import_csv(db, HEAD + entry.replace("8000", "8200"))
    assert ledger.rows(db, "REC-020", "10:17")[-1]["cents"] == 8000
    assert [ledger.check(db, "REC-020", at)["status"]
            for at in ("10:14", "10:15", "10:16", "10:17")] == ["wait", "missing", "missing", "matched"]
    failed = ledger.check(db, "REC-020", "10:17", timeout=True)
    assert (failed["status"], failed["diff_cents"], failed["proof"]) == ("unknown", None, ["TX-020"])


def test_import_csv_atomic(db):
    with pytest.raises(ValueError, match="整批回滚"):
        ledger.import_csv(db, HEAD + ROW + "\n" + ROW.replace("5200", "5201"))
    assert ledger.rows(db, "REC-111", "10:05") == []
    body = "\ufeff" + HEAD + ROW + "\n" + ROW
    assert ledger.import_csv(db, body) == {"inserted": 1, "duplicates": 1}
    assert ledger.import_csv(db, body) == {"inserted": 0, "duplicates": 2}


def test_concurrent_import(db):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ledger.import_csv(db, HEAD + ROW), range(2)))
    assert sorted(r["inserted"] for r in results) == [0, 1]


@pytest.mark.parametrize(
    "bad",
    [
        "A,1",
        ROW.replace("TX-111", "=2+2"),
        ROW.replace("10:01", "09:04"),
        ROW.replace("10:00", "9:00"),
        ROW.replace("5200", "-5"),
        ROW.replace("5200", "5.20"),
        ROW.replace("account", "outside"),
        ROW.replace("10:01", "24:01"),
        ROW.replace("5200", "1000000001"),
        ROW.replace("5200", "0"),
        '"unclosed',
    ],
)
def test_refuse_invalid(db, bad):
    with pytest.raises(ValueError):
        ledger.import_csv(db, HEAD + ROW + "\n" + bad)
    assert ledger.rows(db, "REC-111", "10:20") == []


def test_comparison(db):
    results = ledger.batch(db, "10:20")
    assert [r["status"] for r in results] == [
        "matched",
        "amount",
        "duplicate",
        "missing",
        "business_only",
        "matched",
        "wait",
    ]
    assert [r["diff_cents"] for r in results] == [0, 1000, 0, 8000, -3000, 0, 5600]
    items = ledger.rows(db, "REC-017", "10:20")
    assert ledger.compare("REC-017", "10:05", items)["status"] == "wait"
    assert ledger.compare("REC-017", "10:20", items * 2) == results[0]
    with pytest.raises(ValueError, match="冲突"):
        ledger.compare("REC-017", "10:20", items + [dict(items[0], cents=7)])
    with pytest.raises(ValueError, match="不属于"):
        ledger.compare("REC-018", "10:20", items)
    unknown = ledger.check(db, "REC-017", "10:20", timeout=True)
    assert unknown["status"] == "unknown" and unknown["review"] and not unknown["retry_at"]
    assert unknown["proof"] == ["TX-10086"]
    assert unknown["diff_cents"] is unknown["business_cents"] is None


def test_versioned_rules(db):
    assert rules.grace() == 15 and rules.grace(day="2026-03-02") == 10
    assert rules.grace("demo-b") == 30
    assert rules.by_code("R02")["id"] == "R02-v1"
    assert rules.by_code("R02", day="2026-03-02")["id"] == "R02-v2"
    assert rules.search("R02", day="2025-12-31") == []
    assert len(rules.search("", k=100)) == 8
    assert all(d["tenant"] == "demo-a" for d in rules.search("R02"))
    assert rules.by_code("R02", tenant="demo-c") is None
    assert rules.rule_for("not_found") == ""
    with pytest.raises(ValueError):
        rules.grace(day="2025-12-31")


def test_rule_gap_and_chunk_version(db):
    first = rules.put_rule(db, dict(id="R20-v1", text="旧" * 128, title="补件",
                                    start="2026-03-01", end="2026-03-02"))
    later = rules.put_rule(db, dict(id="R20-v2", text="新" * 129, title="补件",
                                    start="2026-03-03"))
    assert list(dict(rules.chunks(first))) == ["R20-v1@0"]
    assert list(dict(rules.chunks(later))) == ["R20-v2@0", "R20-v2@112"]
    assert rules.by_code("R20", day="2026-03-02", db=db) is None
    for day, expected in [("2026-03-01", first), ("2026-03-02", None), ("2026-03-03", later)]:
        hits = rules.search("R20", day=day, db=db)
        assert [h["id"] for h in hits] == ([expected["id"]] if expected else [])
        if expected:
            assert hits[0]["part"] in dict(rules.chunks(expected))
            assert hits[0]["text"] == expected["text"]


def test_rerank_cannot_recover_dropped_rule():
    parts = {"R02-v1@0": "延迟", "R05-v1@0": "超时", "R08-v1@0": "回放"}
    for width in (1, 2):
        lexical = {"R02-v1@0": 7, "R05-v1@0": 4}
        candidates = rules.fuse(dict(list(lexical.items())[:width]), {"R08-v1@0": 1})
        reranked = rules.rerank("R05", candidates, parts)
        assert ("R05-v1@0" in reranked) == (width == 2)
        if width == 2:
            assert max(reranked, key=reranked.get) == "R05-v1@0"


def test_extra_rules(db):
    first = dict(
        id="R09-v1",
        title="特殊处理",
        text="查验" * 120 + "补录",
        start="2026-01-01",
        end="2026-03-02",
    )
    rules.put_rule(db, first)
    for changes in (
        {},
        {"tenant": "demo-b"},
        {"id": "R09-v2"},
        {"id": "R01-v2"},
        {"id": "R10-v1", "start": "2026-02-29"},
        {"text": ""},
        {"end": "2025-01-01"},
    ):
        with pytest.raises(ValueError):
            rules.put_rule(db, first | changes)
    rules.put_rule(db, dict(first, id="R09-v2", start="2026-03-02", end=None))
    assert rules.by_code("R09", db=db)["id"] == "R09-v1"
    assert rules.by_code("R09", day="2026-03-02", db=db)["id"] == "R09-v2"
    assert rules.search("补录", "demo-b", db=db) == []
    assert rules.search("补录", db=db)[0]["part"] == "R09-v1@224"
    assert len(rules.search("查验", db=db)) == 1


def test_rankings(db):
    assert rules.search("R02", mode="vector") == []
    assert rules.search("R02", mode="bm25")[0]["id"] == "R02-v1"
    assert rules.search("卡住", mode="bm25") == []
    assert rules.search("卡住", mode="vector")[0]["id"] == "R05-v1"
    assert rules.search("R05 延迟", mode="hybrid")[0]["id"] == "R02-v1"
    assert rules.search("R05 延迟")[0]["id"] == "R05-v1"
    assert rules.search("R02 业务查询超时")[0]["id"] == "R02-v1"
    assert rules.by_code(rules.rule_for("unknown"))["id"] == "R05-v1"


def test_neural_path_filters_before_encoding_and_reranks_before_limit(db):
    """用可预测的向量代替网络权重，离线验证上下文隔离和排序顺序。"""
    rules.put_rule(
        db, dict(id="R20-v1", title="其他租户", text="不可见", start="2026-01-01"), "demo-b"
    )

    class LocalModels:
        def encode(self, texts, query=False):
            if query:
                return np.array([[1.0, 0.0]])
            assert len(texts) == 8
            assert all("R02-v2" not in s and "其他租户" not in s for s in texts)
            return np.array([[0.6, 0.8] if "R05" in s else [1.0, 0.0] for s in texts])

        def rank(self, query, texts):
            assert len(texts) == 8
            return [1.0 if "R05" in s else -1.0 for s in texts]

    models = LocalModels()
    first = rules.search("卡住", db=db, k=1, mode="vector", models=models)
    assert first[0]["id"] != "R05-v1"
    ranked = rules.search("卡住", db=db, k=1, mode="rerank", models=models)
    assert ranked[0]["id"] == "R05-v1"
