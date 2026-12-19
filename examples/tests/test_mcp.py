"""所有例子只读合成案例。HTTP 测试只用临时回环端口。"""
import asyncio
import sqlite3
from contextlib import AsyncExitStack, closing
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx2 import ConnectError
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client
from pydantic import ValidationError

from agent.domain import READS
from agent.flow import build, config, initial
from mcp_labs.m21_langchain import delivery_tool
from mcp_labs.m23_testing import check
from mcp_snapshot import capture
from mcp_workshop.local import endpoint, stdio
from mcp_workshop.reader import ReadFailure, discover, make_observer, read
from mcp_workshop.server import make_server
from verify_mcp import check as compare


def test_direct():
    asyncio.run(check("direct", make_server()))


def test_stdio_subprocess():
    asyncio.run(check("stdio", stdio()))


def test_wire():
    exchange = asyncio.run(capture())
    assert [pair["method"] for pair in exchange] == ["server/discover", "tools/list", "tools/call"]
    assert all(pair["request"]["id"] == pair["response"]["id"] for pair in exchange)
    tools = exchange[1]["response"]["result"]["tools"]
    assert {tool["name"] for tool in tools} == set(READS)
    assert all(tool["inputSchema"]["additionalProperties"] is False for tool in tools)
    assert exchange[2]["response"]["result"]["structuredContent"]["status"] == "empty"


def test_http():
    async def exercise():
        async with endpoint(make_server()) as url:
            await check("http", url)

    asyncio.run(exercise())


def test_all_cases(tmp_path):
    path = tmp_path / "tickets.db"

    async def exercise():
        assert await compare(path, "alice") == 7
        assert await compare(path, "bob") == 1

    asyncio.run(exercise())
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone() == (1,)


def test_tool_bounds():
    async def exercise():
        async with Client(make_server("bob")) as client:
            assert await read(client, "query_order", "A17") == "not_found"
            assert await read(client, "query_delivery", "B01") == "empty"
            with pytest.raises(ReadFailure, match="tool_error"):
                await read(client, "query_delivery", "A17")
            with pytest.raises(ReadFailure, match="action_denied"):
                await read(client, "create_ticket", "A17")
            with pytest.raises(ReadFailure, match="identity_mismatch"):
                await make_observer("bob", {})({"owner": "alice"})

    asyncio.run(exercise())


def test_real_deadline():
    async def exercise():
        async with endpoint(make_server(delay=0.6)) as url, Client(url) as client:
            await discover(client)
            with pytest.raises(ReadFailure, match="deadline"):
                await read(client, "query_delivery", "A17", seconds=0.1)

    asyncio.run(exercise())


def test_disconnect():
    async def exercise():
        stopped = False
        try:
            async with AsyncExitStack() as stack:
                async with endpoint(make_server()) as url:
                    client = await stack.enter_async_context(Client(url))
                    assert await read(client, "query_delivery", "A17") == "empty"
                stopped = True
                with pytest.raises(ReadFailure, match="^deadline$"):
                    await read(client, "query_delivery", "A17", seconds=0.3)
        except* ConnectError:
            # 服务停止后，后台连接错误可能先于本地超时，由客户端退出时的任务组报告。
            if not stopped:
                raise

    asyncio.run(exercise())


@pytest.mark.parametrize("data,reason", [
    ({"order_id": "T30", "status": "empty"}, "wrong_order"),
    ({"order_id": "A17", "status": "unexpected"}, "invalid_status"),
])
def test_rejected_observation(tmp_path, data, reason):
    client = AsyncMock()
    client.call_tool.return_value = SimpleNamespace(is_error=False, structured_content=data)
    path = tmp_path / "tickets.db"
    graph = build(InMemorySaver(), path, observer=make_observer("alice", {"query_delivery": client}))
    with pytest.raises(ReadFailure, match=reason):
        asyncio.run(graph.ainvoke(initial("test", "alice", "A17", 20), config("test")))
    assert not path.exists()
    assert "query_delivery" not in graph.get_state(config("test")).values["facts"]


def test_langchain_wrapper():
    async def exercise():
        async with Client(make_server()) as client:
            tool = await delivery_tool(client)
            assert await tool.ainvoke({"order_id": "T30"}) == "timeout"
            with pytest.raises(ValidationError):
                await tool.ainvoke({"order_id": "T30", "owner": "bob"})

    asyncio.run(exercise())


def test_repeated_cursor():
    client = AsyncMock()
    client.list_tools.return_value = SimpleNamespace(tools=[], next_cursor="repeat")
    with pytest.raises(ReadFailure, match="invalid_pagination"):
        asyncio.run(discover(client))
    assert client.list_tools.await_count == 2
