"""多订单、角色范围、并发、评测与真实 SDK 的无网络测试。"""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp import Client
from openai import AsyncOpenAI

from mcp_workshop.server import make_server
from multi_case.api import app
from multi_case.bench import DEV, HOLDOUT, compare, score
from multi_case.graph import Batch, build, merge, run
from multi_case.team import APPROVED, inspect_order, review
from multi_labs.u18_isolation import accept, project
from multi_labs.u20_recovery import exercise
from try_multi import selector


def test_comparison():
    assert len(DEV) == 20 and len(HOLDOUT) == 10
    for samples, expected in [(DEV, [94, 82, 82]), (HOLDOUT, [86, 75, 75])]:
        results = asyncio.run(compare(samples))
        assert list(results) == ["fixed", "single", "team"]
        assert [s["calls"] for s in results.values()] == expected
        assert all(s["passed"] == s["supported"] == len(samples) for s in results.values())


def test_scope_and_dedup():
    with TestClient(app) as c:
        body = {"orders": ["T30", "A17", "T30", "B01"], "minute": 20}
        a = c.post("/investigations", json=body).json()
        assert [i["order"] for i in a] == ["T30", "A17", "B01"]
        assert [i["status"] for i in a] == ["unknown", "review", "not_found"]
        b = c.post("/investigations", json=body, headers={"x-demo-key": "demo-b"}).json()
        assert [i["status"] for i in b] == ["not_found", "not_found", "no_evidence"]
        assert b[-1]["evidence"]["search_rules"] == {}
        assert b[1]["evidence"] == {"query_order": "not_found"}
        assert c.post("/investigations", json=body, headers={"x-demo-key": "bad"}).status_code == 401


@pytest.mark.parametrize("change", [
    {"orders": []}, {"orders": ["A17"] * 9}, {"orders": ["bad"]},
    {"owner": "bob"}, {"minute": -1}, {"minute": True},
])
def test_invalid_context(change):
    with TestClient(app) as c:
        data = {"orders": ["A17"], "minute": 20, **change}
        assert c.post("/investigations", json=data).status_code == 422


def test_supervisor_boundaries():
    seen = []

    async def pick(role, options, context):
        seen.append((role, options, context))
        if role == "reviewer":
            return "hold"
        return options[0]

    async def check():
        async with Client(make_server()) as c:
            row = await inspect_order(c, "A17", 20, "team", pick)
            assert row["status"] == "hold"
            assert seen[3] == ("specialist", ("search_rules",), {"kind": "普通"})
            assert seen[4][0] == "specialist" and set(seen[4][2]) == {"kind", "rule"}
            assert "query_payment" not in seen[-1][2]
            assert all("owner" not in context for _, _, context in seen)
            row = await inspect_order(c, "A17", 20, "team", AsyncMock(return_value="ticket"))
            assert row["status"] == "blocked" and not row["trace"]

    asyncio.run(check())


def test_cross_order():
    client = AsyncMock()
    client.call_tool.return_value = SimpleNamespace(
        is_error=False, structured_content={"order_id": "B01", "status": "普通"})
    row = asyncio.run(inspect_order(client, "A17", 20, "team"))
    assert row["status"] == "unavailable"
    assert row["trace"][0]["error"] == "wrong_order"
    assert not row["facts"]


def test_conflict():
    req = project({"delivery": "empty", "job": "J1", "kind": "普通"})
    with pytest.raises(ValueError, match="任务不匹配"):
        accept(req, {"ref": "J2", "rule": "A1"})
    facts = {"query_order": "预售", "query_payment": "paid", "query_delivery": "empty",
             "search_rules": {"id": "A1", "text": "普通商品"}}
    assert review(facts, 20) == "conflict"


def test_bad_merge():
    with pytest.raises(ValueError, match="inconsistent_batch"):
        merge({"orders": ["A17"], "rows": [{"order": "A17"}, {"order": "A17"}]})


def test_partial_retry():
    assert exercise() == (["empty", "paid"], 1, 2)


def test_evidence_and_order():
    async def check():
        batch = Batch(orders=["A17"], minute=20)
        async with Client(make_server()) as c:
            rows = await run(build(c), batch)
        steps = rows[0]["trace"]
        steps[1], steps[2] = steps[2], steps[1]
        assert score(rows, batch.orders, ["review"]) == (True, True)
        assert steps[-1] == {"role": "reviewer", "accepted": True}
        steps[0]["role"] = "reviewer"
        assert score(rows, batch.orders, ["review"]) == (True, False)
        steps[0]["role"] = "investigator"
        rows[0]["facts"]["search_rules"]["id"] = "A2"
        assert score(rows, batch.orders, ["review"]) == (True, False)
        assert score([], batch.orders, ["review"]) == (False, False)

    asyncio.run(check())


def test_no_network_model():
    def fake(request):
        data = json.loads(request.content)
        assert not data["store"] and not data["parallel_tool_calls"]
        assert "owner" not in data["input"]
        name = data["tools"][0]["name"]
        return httpx.Response(200, json={
            "id": "resp_sample", "object": "response", "created_at": 1, "status": "completed",
            "model": "sample", "output": [{"type": "function_call", "call_id": "first",
                                           "name": name, "arguments": "{}"}],
            "usage": {"input_tokens": 10, "output_tokens": 3, "total_tokens": 13},
        })

    async def check():
        usage = []
        http = httpx.AsyncClient(transport=httpx.MockTransport(fake))
        async with AsyncOpenAI(api_key="offline", http_client=http, max_retries=0,
                               base_url="https://example.invalid/v1/") as api:
            async with Client(make_server()) as c:
                pick = selector(api, "sample", usage)
                rows = await run(build(c, "team", pick),
                                 Batch(orders=["A17", "T30", "P40"], minute=20))
                assert [r["status"] for r in rows] == ["review", "unknown", "presale"]
                assert len(usage) == 7
        assert sum(u.input_tokens for u in usage) == 70

    asyncio.run(check())


def test_bad_payload_does_not_break_sibling():
    async def check():
        async with Client(make_server()) as real:
            async def call(name, args):
                if args["order_id"] == "A17":
                    return SimpleNamespace(is_error=False, structured_content={"status": "普通"})
                return await real.call_tool(name, args)

            batch = Batch(orders=["A17", "T30"], minute=20)
            bad, good = await run(build(SimpleNamespace(call_tool=call)), batch)
            assert bad["status"] == "unavailable"
            assert bad["trace"][0]["error"] == "invalid_payload"
            assert good["status"] == "unknown"

    asyncio.run(check())


@pytest.mark.parametrize("evidence", [
    {"id": "A1", "text": "错误正文"},
    {"id": "A1", "text": APPROVED["A1"], "extra": "private_note"},
])
def test_untrusted_rule(evidence):
    async def check():
        async with Client(make_server()) as real:
            async def call(name, args):
                if name == "search_rules":
                    data = {**args, "evidence": evidence}
                    return SimpleNamespace(is_error=False, structured_content=data)
                return await real.call_tool(name, args)

            row = await inspect_order(SimpleNamespace(call_tool=call), "A17", 20, "team")
            assert row["status"] == "conflict"
            assert "search_rules" not in row["facts"]
            assert "private_note" not in str(row)

    asyncio.run(check())
