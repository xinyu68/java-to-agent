import json
from dataclasses import replace

import pytest

from try_context_packet import NEW, OLD, TASK, packet, regression

VISIBLE = {("alice", "T30"), ("alice", "A17")}


def test_corrected_order_and_budget():
    text = packet(TASK, VISIBLE, [OLD, NEW], 100)
    assert json.loads(text)["结果"] == "timeout" and "A17" not in text
    assert "重试日志" not in text and "c2" in text
    assert packet(TASK, VISIBLE, [NEW], len(text)) == text
    with pytest.raises(ValueError, match="空间"):
        packet(TASK, VISIBLE, [NEW], len(text) - 1)
    with pytest.raises(PermissionError):
        packet(TASK, set(), [NEW], 100)


@pytest.mark.parametrize("bad", [
    [OLD], [NEW, NEW], [replace(NEW, owner="bob")], [replace(NEW, revision=1)],
    [replace(NEW, call="c1")], [replace(NEW, status="")], [replace(NEW, reply_to="")],
])
def test_invalid_evidence(bad):
    with pytest.raises(ValueError):
        packet(TASK, VISIBLE, bad, 100)


def test_equal_totals_can_hide_regressions():
    assert regression("v1") == ["timeout"]
    assert regression("v2") == ["empty"]
