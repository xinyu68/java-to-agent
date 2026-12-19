import pytest

from rag.cases import DAY, DOCS
from rag.core import visible
from try_hybrid import explain, normalize_code, replay, window


def test_width_and_delimiters():
    assert normalize_code(" Ｒ０２－ｖ１ ") == "r02-v1"
    assert normalize_code("R02-v10") != normalize_code("R02-v1")
    for entry in ("R02 v1", "R02/v1", "", "-"):
        with pytest.raises(ValueError):
            normalize_code(entry)


def test_breakdown():
    allowed = visible(DOCS, "alice", DAY)
    parts, total = explain(allowed, "A6", "E10086 查询 查询")
    assert parts == {"e10086": (1, 1.9987), "查询": (3, 1.1487)}
    assert total == 3.1474


def test_window_before_fusion():
    pairs = (["A6"], ["A10", "A6", "A8"])
    assert window(*pairs, 1) == ["A10", "A6"]
    assert window(*pairs, 2) == ["A6", "A10"]
    with pytest.raises(ValueError):
        window(*pairs, 0)


def test_reranker_needs_the_answer_in_its_pool():
    assert replay(1) == (["A3"], "A3", False)
    assert replay(2) == (["A3", "A1"], "A1", True)
    assert replay(6)[1:] == ("A1", True)
    with pytest.raises(ValueError):
        replay(0)
