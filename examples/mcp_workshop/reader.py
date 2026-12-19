"""客户端只接受预先审核过的名称、订单号和业务状态。"""
import asyncio
from time import perf_counter

from mcp import Client

from agent.domain import READS, execute
from agent.flow import event
from mcp_workshop.server import Order, Result, Rule

VALUES = {
    "query_order": {"普通", "预售", "not_found"},
    "query_payment": {"paid", "unpaid"},
    "query_delivery": {"sent", "empty", "timeout"},
}


class ReadFailure(RuntimeError):
    """工具无法提供已核实的观察。调用方应停止自动判定。"""


async def discover(client: Client):
    names = set()
    cursor = None
    seen = set()
    while True:
        if cursor in seen or len(seen) >= 32:
            raise ReadFailure("invalid_pagination")
        seen.add(cursor)
        page = await client.list_tools(cursor=cursor)
        names.update(t.name for t in page.tools if t.name in READS)
        cursor = page.next_cursor
        if not cursor:
            return names


async def read(client: Client, name: str, order_id: str, *, seconds=5):
    if name not in READS:
        raise ReadFailure("action_denied")
    args = Order(order_id=order_id).model_dump()
    try:
        async with asyncio.timeout(seconds):
            result = await client.call_tool(name, args)
    except TimeoutError as exc:
        raise ReadFailure("deadline") from exc
    if result.is_error:
        raise ReadFailure("tool_error")
    schema = Rule if name == "search_rules" else Result
    data = schema.model_validate(result.structured_content)
    if data.order_id != order_id:
        raise ReadFailure("wrong_order")
    if isinstance(data, Rule):
        return data.evidence
    if data.status not in VALUES[name]:
        raise ReadFailure("invalid_status")
    return data.status


def make_observer(owner, routes):
    """routes 来自应用配置。未迁移的工具走本地函数，调用失败不得自动降级成查空。"""
    async def observe(state):
        if state["owner"] != owner:
            raise ReadFailure("identity_mismatch")
        start = perf_counter()
        name, order = state["action"], state["order"]
        if name in routes:
            value = await read(routes[name], name, order)
            source = "mcp"
        else:
            value = execute(owner, order, name)
            source = "local"
        elapsed = round((perf_counter() - start) * 1000, 3)
        return {"facts": {**state["facts"], name: value},
                **event("tool", name=name, source=source, ms=elapsed)}

    return observe
