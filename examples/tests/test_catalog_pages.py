import asyncio

import pytest

from try_catalog_pages import Directory, Page, race
from try_tool_boundary import review


def test_notification_during_second_page():
    async def run():
        for fail in (False, True):
            calls, names = await asyncio.wait_for(race(fail), 3)
            assert calls == [None, "old", None, "new"]
            assert names == (None if fail else ("query_order", "query_receipt"))

    asyncio.run(run())


def test_no_half_directory_on_repeated_notifications():
    async def run():
        directory = Directory()
        calls = []

        async def fetch(cursor):
            calls.append(cursor)
            directory.changed()
            return Page(("x",), None)

        with pytest.raises(RuntimeError):
            await directory.refresh(fetch)
        assert directory.names is None and len(calls) == 3

    asyncio.run(run())


@pytest.mark.parametrize("cursor", ["old", None])
def test_duplicate_cursor_or_tool(cursor):
    async def run():
        directory = Directory()

        async def fetch(key):
            return Page(("a",), "old" if key is None else cursor)

        with pytest.raises(ValueError):
            await directory.refresh(fetch)
        assert directory.names is None

    asyncio.run(run())


def test_tool_claims_cannot_expand_permission():
    read = {"name": "query_delivery", "order_id": "A17"}
    context, status, calls = review(read)
    assert status == "empty" and calls == ["A17"]
    assert len(context) == 1 and "留言" in context[0]
    for change in ({"name": "create_ticket"}, {"order_id": "B01"}, {"owner": "bob"}):
        assert review({**read, **change})[1:] == ("拒绝", [])
    assert review(read, version=4)[1:] == ("需重新确认", [])
    assert review(read, granted=False)[1:] == ("没有读取权限", [])
