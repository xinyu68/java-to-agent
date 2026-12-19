import asyncio
from decimal import Decimal

import pytest

from try_llm_limits import distribution, estimate, read_batch


def test_sampling():
    scores = {"分页": 2, "筛选": 1, "导出": 0}
    assert distribution(scores, 1, 0.8) == {"分页": 0.7311, "筛选": 0.2689}
    assert distribution(scores, 0.5, 0.8) == {"分页": 1.0}
    with pytest.raises(ValueError):
        distribution(scores, 0, 0.8)


def test_cost():
    assert estimate([(1000, 400, 100), (2000, 0, 50)]) == Decimal("0.0066")
    assert estimate([(1, 0, 0), None]) is None
    with pytest.raises(ValueError):
        estimate([(0, 1, 0)])


def test_feedback():
    seen = []

    async def read(doc):
        if doc == 7:
            await asyncio.sleep(0)
        seen.append(doc)
        return str(doc)

    calls = [("a", 7), ("b", 8)]
    with pytest.raises(PermissionError):
        asyncio.run(read_batch(calls, {7}, read))
    with pytest.raises(ValueError):
        asyncio.run(read_batch([("a", 7), ("a", 7)], {7}, read))
    assert not seen
    rows = asyncio.run(read_batch(calls, {7, 8}, read))
    assert seen == [8, 7]
    assert [(r["call_id"], r["output"]) for r in rows] == [("a", "7"), ("b", "8")]
