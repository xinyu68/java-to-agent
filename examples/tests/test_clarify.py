from unittest.mock import Mock

import pytest

from agent_labs.a01_clarify import target
from agent_labs.a05_short import payment, walk
from agent_labs.a09_compare import inspect
from agent_labs.a09_langchain import automatic, manual


@pytest.mark.parametrize("choice,expected,count", [
    (None, "请先选择订单", 0),
    ("A17", "已扣款", 1),
    ("B01", "无法确认付款", 1),
    ("X99", "无法确认订单", 0),
])
def test_clarify(choice, expected, count):
    visible = ["A17", "B01"]
    read = Mock(side_effect=payment)
    result, reads = walk(visible, choice, ["payment", "answer"], read)
    assert result == expected
    assert len(reads) == read.call_count == count
    for method in manual, automatic:
        runner = Mock(side_effect=method)
        assert inspect(visible, choice, runner) == (expected, count)
        assert runner.call_count == count
        if count:
            runner.assert_called_once_with(choice)


def test_early_stop():
    assert target([], None)[0] is None
    assert target(["A17"], None)[0] == "A17"
    assert target(["A17"], "X99")[0] is None
    read = Mock(side_effect=payment)
    assert walk(["A17"], None, ["answer"], read) == ("无法确认付款", [])
    assert walk(["A17"], None, ["ticket"], read) == ("动作未开放", [])
    assert walk(["A17"], None, ["payment"] * 4, read) == ("停止重复查询", ["A17"])
    read.assert_called_once_with("A17")
