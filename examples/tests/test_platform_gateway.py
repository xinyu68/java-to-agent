import pytest

from production_labs.p25_platform import BATCH, LOAD, ONLINE, Job, identify, simulate
from production_labs.p27_release import (
    CASES,
    NEW,
    OLD,
    Plan,
    Request,
    Router,
    replay,
    rollback,
    routes,
)
from try_gateway_trace import CUT, timeline
from verify_platform import run


def test_tenant_and_capabilities():
    assert identify("desk-service") == ONLINE
    assert identify("eval-worker") == BATCH
    with pytest.raises(PermissionError):
        identify("unknown")
    assert routes(NEW, "desk-service") == ("light-2", "core-1")
    assert routes(NEW, "eval-worker") == ("core-1", "standby-1")
    with pytest.raises(ValueError):
        routes(Plan("bad", ("light-2", "core-1")), "eval-worker")


@pytest.mark.parametrize("separate", [False, True])
def test_wallet_and_wait(separate):
    results = simulate(separate)
    rows = results["jobs"]
    assert rows["B4"] == {"status": "quota", "start": None, "end": 1, "cost": 0}
    assert rows["O3"] == {"status": "cancelled", "start": None, "end": 4, "cost": 0}
    assert rows["B3"]["end"] == (18 if separate else 12)
    assert results["invoices"]["batch"] == {"spent": 24, "free": 0, "pending": 0}
    assert results["invoices"]["online"]["spent"] == (20 if separate else 0)
    for owner in (ONLINE, BATCH):
        assert sum(results["invoices"][owner.name].values()) == owner.quota
    for _, active, _ in results["trace"]:
        assert len(active) <= 2
        if separate:
            assert len({key[0] for key in active}) == len(active)
    for index, name in enumerate(("O1", "O2"), 1):
        if separate:
            assert rows[name]["start"] - index == index - 1
        else:
            assert rows[name]["end"] - index == 3
            assert rows[name]["status"] == "timeout"


def test_large_batch_does_not_take_reserved_slot():
    traffic = tuple(Job(f"J{i}", "eval-worker", 0) for i in range(50))
    result = simulate(True, traffic + (Job("Desk", "desk-service", 1),))
    assert result["jobs"]["Desk"]["start"] == 1
    assert sum(item["status"] == "quota" for item in result["jobs"].values()) == 47


def test_cancel_during_work_and_wait_deadline():
    data = simulate(True, (Job("A", "desk-service", 0, 1), Job("B", "desk-service", 0)))
    assert data["jobs"]["A"]["status"] == "cancelled"
    assert data["jobs"]["A"]["cost"] == 10
    assert data["jobs"]["B"]["start"] == 1
    result = simulate(True, (Job("A", "desk-service", 0), Job("B", "desk-service", 0)))
    assert result["jobs"]["B"]["start"] == 2
    with pytest.raises(ValueError):
        simulate(True, LOAD + (LOAD[0],))


def test_bills_and_partial_failure():
    data = run()
    assert timeline("O3", CUT)[1:] == ("查询", "中断")
    for row in data["release"]:
        assert row["attempts"] == 6 and row["failed_attempts"] == 2
        assert row["completed"] == 4
        assert row["bills"]["batch"] == (56, 0, 2, 28.0)
        interrupted = row["cases"][2]
        assert len(interrupted["attempts"]) == 1 and interrupted["has_content"]
        assert interrupted["status"] == "中断" and not interrupted["ok"]
        assert [a["outcome"] for a in row["cases"][1]["attempts"]] == [503, 200]
        assert all(not {"text", "prompt", "api_key"} & set(entry) for entry in row["cases"])
    old, new = data["release"]
    assert old["bills"]["online"] == (68, 1, 2, None)
    assert new["bills"]["online"] == (52, 1, 1, None)
    assert old["cases"][0]["ok"] and not new["cases"][0]["ok"]


def test_cutover_and_no_double_use():
    before, after = rollback()
    assert before["attempts"][0]["model"] == "light-2" and not before["ok"]
    assert after["attempts"][0]["model"] == "core-1" and after["ok"]
    router = Router()
    router.begin(CASES[0])
    with pytest.raises(ValueError):
        router.begin(CASES[0])
    router.finish("O1")
    with pytest.raises(ValueError):
        router.begin(CASES[0])


def test_comparison_needs_same_inputs():
    for edited in (CASES[1:], CASES + (CASES[0],),
                   CASES[1:] + (Request("O1", "eval-worker", "ordinary"),)):
        with pytest.raises(ValueError):
            replay(OLD, edited)
