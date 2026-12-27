"""同一批合成订单在协议、应用和任务恢复边界上的结果。"""
import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client
from mcp.shared.exceptions import MCPError

from agent.domain import READS
from agent.flow import build, config, initial
from mcp_labs.m02_choices import forward
from mcp_labs.m04_protocol import receive, response
from mcp_labs.m08_errors import inspect_delivery
from mcp_labs.m09_resources import URI, library, resolve
from mcp_labs.m11_client import tool_names
from mcp_labs.m12_calling import checked_status
from mcp_labs.m14_http import outcome, sample
from mcp_labs.m17_integration import adapter, orders
from mcp_labs.m19_safety import Approval, invoke
from mcp_labs.m20_reliability import bounded, simulate
from mcp_labs.m21_langchain import checked_reply, delivery_tool, replay
from mcp_workshop.reader import ReadFailure, discover, make_observer, read
from mcp_workshop.server import make_server
from rag.cases import DOCS
from verify_mcp_resume import count_tickets, investigate


def test_two_ids_and_notifications():
    proposal = {"call_id": "c8", "name": "query_delivery", "arguments": '{"order_id":"T30"}'}
    assert forward(proposal, 7) == (7, {"orderNo": "T30"}, {"call_id": "c8", "output": "timeout"})
    with pytest.raises(ValueError, match="不回填"):
        forward(proposal, 8, lambda _: {"order_id": "A17", "status": "sent"})
    waiting = {7: "A17", 8: "D20"}
    partial = {"resultType": "input_required", "inputRequests": {}}
    assert receive(waiting, {**response, "result": partial}) == "需要补充输入"
    notice = {"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}
    assert receive(waiting, notice) == "通知" and waiting == {8: "D20"}
    body = {"order_id": "D20", "status": "sent"}
    complete = {**response["result"], "structuredContent": body, "content": []}
    assert receive(waiting, {**response, "id": 8, "result": complete}) == ("D20", "sent")
    assert not waiting
    with pytest.raises(ValueError, match="编号"):
        receive(waiting, response)
    assert receive({7: "A17"}, {"jsonrpc": "2.0", "id": 7, "error": {}}) == "协议错误"
    assert receive({7: "A17"}, {**response, "result": {**complete, "isError": True}}) == "停止"


def test_errors_without_text():
    client = AsyncMock()
    client.call_tool.side_effect = [
        Obj(is_error=True, content=[]), Obj(is_error=True, content=[Obj(type="image")]),
        Obj(is_error=False, structured_content={"order_id": "T30", "status": "timeout"}),
        TimeoutError(),
    ]
    for expected in ("工具失败", "工具失败", "状态未知", "通信超时"):
        assert asyncio.run(inspect_delivery(client, "T30")) == expected


def test_resource_change_and_revocation():
    async def verify():
        rows = {"delivery": {"version": 1, "text": "15 分钟"}}
        allowed = {"delivery"}
        async with Client(library(rows, allowed)) as client:
            first = await client.list_resource_templates()
            assert await resolve(client, URI, 1) == "15 分钟"
            rows["delivery"] = {"version": 2, "text": "20 分钟"}
            assert first.resource_templates == (await client.list_resource_templates()).resource_templates
            assert await resolve(client, URI) == "20 分钟"
            assert await resolve(client, URI, 1) == "旧引用已失效"
            allowed.clear()
            with pytest.raises(MCPError):
                await resolve(client, URI)

    asyncio.run(verify())


@pytest.mark.parametrize("method", [discover, tool_names])
@pytest.mark.parametrize("last", [None, "p2", RuntimeError("中途失败")])
def test_page_two(method, last):
    client = Obj(server_capabilities=Obj(tools=object()), list_tools=AsyncMock())
    client.list_tools.side_effect = [
        Obj(tools=[], next_cursor="p2"),
        last if isinstance(last, Exception) else Obj(tools=[Obj(name="query_delivery")], next_cursor=last),
    ]
    if last is None:
        assert list(asyncio.run(method(client))) == ["query_delivery"]
    else:
        with pytest.raises((ValueError, RuntimeError)):
            asyncio.run(method(client))
    assert [item.kwargs["cursor"] for item in client.list_tools.await_args_list] == [None, "p2"]


def test_delivery_enum():
    assert checked_status("A17", {"order_id": "A17", "status": "sent"}) == "sent"
    for order, status in (("A17", "paid"), ("A17", "delayed"), ("D20", "sent")):
        with pytest.raises(ValueError):
            checked_status("A17", {"order_id": order, "status": status})


def test_http_reply_and_progress_are_different():
    streamed = asyncio.run(sample(False))
    ordinary = asyncio.run(sample(True))
    assert streamed["type"] == "text/event-stream" and streamed["progress"] == 1
    assert ordinary["type"] == "application/json"
    assert outcome(streamed) == outcome(ordinary) == "empty"
    assert outcome({"ended": True, "progress": 1}) == "未完成"


def test_business_boundary():
    async def verify():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=orders), base_url="http://local") as http:
            async with Client(adapter(http)) as client:
                response = await client.call_tool("query_delivery", {"order_id": "D20"})
                assert response.structured_content == {"order_id": "D20", "status": "sent"}
                assert "internalNote" not in str(response.content)
                assert await read(client, "query_delivery", "D20") == "sent"
                state = {"owner": "alice", "order": "N00", "action": "query_delivery", "facts": {}}
                with pytest.raises(ReadFailure, match="tool_error"):
                    await make_observer("alice", {"query_delivery": client})(state)
                assert not state["facts"]

    asyncio.run(verify())


@pytest.mark.parametrize("order,status,code", [("T30", "SENT", 200), ("A17", "NEW", 200), ("A17", "PENDING", 503)])
def test_bad_dto(order, status, code):
    async def verify():
        def reply(request):
            return httpx.Response(code, json={"orderId": order, "deliveryState": status})

        async with httpx.AsyncClient(transport=httpx.MockTransport(reply), base_url="http://local") as http:
            async with Client(adapter(http)) as client:
                with pytest.raises(ReadFailure, match="tool_error"):
                    await read(client, "query_delivery", "A17")

    asyncio.run(verify())


def test_wrong_provider_and_revision():
    lookup = Mock(return_value="empty")
    call = {"name": "query_delivery", "order_id": "A17"}
    confirmed = Approval("A17", "a", 1)
    for provider, revision in (("b", 1), ("a", 2)):
        assert invoke(call, confirmed, {"query_delivery": (provider, revision, lookup)}) == "需重新确认"
    lookup.assert_not_called()
    assert invoke(call, confirmed, {"query_delivery": ("a", 1, lookup)}) == "empty"
    lookup.assert_called_once_with("A17")


def test_retry_budget():
    assert asyncio.run(simulate(300)) == ("empty", [500, 400])
    assert asyncio.run(simulate(301)) == ("budget", [500])
    fetch = AsyncMock()
    assert asyncio.run(bounded(AsyncMock(), fetch, total=499)) == "budget"
    fetch.assert_not_awaited()


def test_agent_checks_order_and_observation():
    async def verify():
        async with Client(make_server()) as client:
            for final, verdict in [("未发放", "拦截"), ("状态未知", "状态未知")]:
                offered, history, result = await replay(client, "T30", final)
                assert offered and all(tools == ["query_delivery"] for tools in offered)
                assert [m.type for m in history] == ["human", "ai", "tool", "ai"]
                assert history[2].tool_call_id == "d7" and history[2].content == "timeout"
                assert result == verdict
                wrong = history[2].model_copy(update={"tool_call_id": "d8"})
                assert checked_reply([*history[:2], wrong, history[-1]], "T30") == "拦截"
            tool = await delivery_tool(client, bound_order="T30")
            with pytest.raises(PermissionError):
                await tool.ainvoke({"order_id": "A17"})

    asyncio.run(verify())


def test_persistent_scope_and_routes(tmp_path):
    async def verify():
        assert await investigate(tmp_path, "alice") == ("review", list(READS))
        with pytest.raises(PermissionError):
            await investigate(tmp_path, "bob", "approve")
        with pytest.raises(ReadFailure, match="missing_route"):
            await investigate(tmp_path, "alice", "reject", only=READS[:-1])
        assert await investigate(tmp_path, "alice", "reject") == ("rejected", [])
        assert count_tickets(tmp_path) == 0
        with pytest.raises(ValueError):
            await investigate(tmp_path, "alice", "approve")

    asyncio.run(verify())


# region evidence
@pytest.mark.parametrize("order,key,tamper,expected", [
    ("P40", "A1", False, "wrong_rule"),
    ("P40", "A2", True, "wrong_rule"),
    ("P40", "A2", False, "presale"),
    ("A17", "A1", False, "review"),
])
def test_rule_scope(tmp_path, order, key, tamper, expected):
    text = next(row.body for row in DOCS if row.key == key)
    remote = AsyncMock()
    remote.call_tool.return_value = Obj(is_error=False, structured_content={
        "order_id": order, "evidence": {"id": key, "text": text + ("多一句" if tamper else "")},
    })
    observer = make_observer("alice", {"search_rules": remote})
    writer = Mock()
    app = build(InMemorySaver(), tmp_path / "tickets.db", writer=writer, observer=observer)
    cfg = config("case")
    request = initial("case", "alice", order, 20)
    if expected == "wrong_rule":
        with pytest.raises(ReadFailure, match=expected):
            asyncio.run(app.ainvoke(request, cfg))
        assert "search_rules" not in app.get_state(cfg).values["facts"]
    else:
        result = asyncio.run(app.ainvoke(request, cfg))
        assert result["status"] == expected
        assert bool(result.get("__interrupt__")) == (expected == "review")
    writer.assert_not_called()
# endregion evidence


def test_unknown_payment_and_no_rule(tmp_path):
    async def verify():
        async with Client(make_server()) as client:
            observe = make_observer("alice", {name: client for name in READS})
            graph = build(InMemorySaver(), tmp_path / "ticket.db", observer=observe)
            result = await graph.ainvoke(initial("unknown", "alice", "X60", 25), config("unknown"))
            assert result["status"] == "payment_unknown"
            assert set(result["facts"]) == {"query_order", "query_payment"}

    asyncio.run(verify())
