import asyncio

from try_gateway_trace import BEFORE, CUT, MISSING, OK, attempts, backpressure, invoice, timeline


def test_incomplete_stream_never_stitches_another_provider():
    rows, text, done = timeline("T2", CUT)
    assert rows == [("T2", "主", 240, None)]
    assert (text, done) == ("查询", "中断")
    assert timeline("T2", BEFORE, CUT)[1:] == ("查询", "中断")
    assert timeline("T1", BEFORE)[0] == [("T1", "主", 140, 12), ("T1", "备", 440, 28)]


def test_count_failed_and_unknown_attempts():
    good = timeline("T1", BEFORE)
    assert invoice([good]) == (40, 0, 1, 40)
    failed = timeline("T0", BEFORE, BEFORE)
    assert invoice([failed]) == (24, 0, 0, None)
    assert invoice([failed, timeline("T2", OK)]) == (52, 0, 1, 52)
    assert invoice([good, timeline("T2", CUT), timeline("T3", MISSING)]) == (40, 2, 2, None)


def test_backpressure_and_retry():
    assert len(attempts(["a", "b"], 2, 2)) == 8
    assert len(attempts(["a", "b"], 1, 2)) == 4
    assert asyncio.run(asyncio.wait_for(backpressure(), 5)) == [
        "A执行", "B排队", "C拒绝", "A完成", "B跳过",
    ]
