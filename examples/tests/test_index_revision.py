import pytest

from try_index_revision import align, cached


@pytest.mark.parametrize("rows", [
    [(1, [0, 1])], [(0, [1, 1]), (0, [2, 2])], [(0, [1, 1]), (2, [2, 2])],
    [(1, [float("nan"), 1])], [(0, [0, 0])], [(0, [1])],
])
def test_invalid_batches(rows):
    with pytest.raises(ValueError):
        align(["A", "B"], rows, 2)


def test_alignment():
    assert align(["A", "B"], [(1, [0, 1]), (0, [3, 4])], 2) == {
        "A": (0.6, 0.8), "B": (0, 1)
    }


def test_cached_results():
    cache = {(("alice", 1), "q"): [("A", 1), ("B", 2)]}
    rows = {"A": (1, "a"), "B": (2, "b")}

    def get(scope):
        return cached(cache, scope, "q", lambda: rows)

    assert get(("alice", 1)) == ["a", "b"]
    assert get(("bob", 1)) is None
    assert get(("alice", 2)) is None
    rows["B"] = (3, "new")
    assert get(("alice", 1)) is None
    del rows["B"]
    assert get(("alice", 1)) is None
