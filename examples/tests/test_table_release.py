from dataclasses import replace

import pytest

from try_table_release import (
    HEADER,
    NEW,
    OLD,
    PAGES,
    QUESTION,
    compare,
    parse,
    publish,
    search,
)


def test_validate_page_and_note_before_indexing():
    a, b = parse(PAGES)
    assert a.key == "p1-t3-r1-v1" and b.key == "p2-t3-r1-v1"
    assert "1999 分" in b.body and "预售按约定发货日核对" in b.body
    for bad in [
        ("表4", HEADER, PAGES[1][2], {}),
        ("表3续", HEADER[::-1], PAGES[1][2], {}),
        ("表3续", HEADER, PAGES[1][2], {}),
        ("表3续", HEADER, PAGES[0][2], {}),
    ]:
        with pytest.raises(ValueError):
            parse([PAGES[0], bad])


def test_two_versions_and_rollback():
    rows = parse(PAGES)
    old, new = publish(rows, OLD), publish(rows, NEW)
    for encoder, index in [(OLD, old), (NEW, new), (OLD, old)]:
        assert search(QUESTION, encoder, index)[0] == "p2-t3-r1-v1"
    for other in (NEW, replace(OLD, version="fresh"), replace(OLD, features=OLD.features[::-1])):
        with pytest.raises(ValueError, match="不配套"):
            search(QUESTION, other, old)


def test_check_order_before_and_after_rerank():
    lexical, dense, mixed, reranked = compare()
    assert set(lexical) == set(dense) == set(mixed) == set(reranked)
    assert reranked[0] == "p2-t3-r1-v1"

    assert lexical[0] == "p3-summary-v1"
    assert dense[0] == mixed[0] == reranked[0]
    assert mixed == reranked
