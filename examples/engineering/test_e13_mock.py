from unittest.mock import Mock


def enrich(doc_id: int, lookup) -> dict:
    try:
        title = lookup(doc_id)
    except TimeoutError:
        return {"state": "retry"}
    if title is None:
        return {"state": "missing"}
    return {"state": "ok", "title": title}


def test_success():
    lookup = Mock(return_value="指南")
    assert enrich(7, lookup) == {"state": "ok", "title": "指南"}
    lookup.assert_called_once_with(7)


def test_timeout():
    lookup = Mock(side_effect=TimeoutError)
    assert enrich(7, lookup) == {"state": "retry"}
    lookup.assert_called_once_with(7)
