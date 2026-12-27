"""三个订单事实取自 Java，规则检索复用本地 MCP。整条路由由服务端选择。"""
import json
from contextlib import asynccontextmanager

import httpx
from mcp import Client
from mcp.types import CallToolResult

from mcp_workshop.reader import ReadFailure
from mcp_workshop.server import Order, make_server
from production.telemetry import wire

PATHS = {"query_order": "order", "query_payment": "payment", "query_delivery": "delivery"}
KEYS = {"alice": "demo-a", "bob": "demo-b"}


# region contract
def check_delivery_schema(tool):
    schema = tool.input_schema
    fields = schema.get("properties", {})
    if (tool.name != "query_delivery" or schema.get("type") != "object"
            or not isinstance(fields, dict) or set(fields) != {"order_id"}
            or not isinstance(fields["order_id"], dict)
            or schema.get("required") != ["order_id"] or schema.get("additionalProperties") is not False
            or fields["order_id"].get("type") != "string"):
        raise ReadFailure("invalid_tool_schema")


def delivery_payload(reply):
    if reply.is_error or len(reply.content) != 1 or reply.content[0].type != "text":
        raise ReadFailure("invalid_tool_reply")
    try:
        data = json.loads(reply.content[0].text)
    except ValueError as exc:
        raise ReadFailure("invalid_tool_reply") from exc
    if not isinstance(data, dict):
        raise ReadFailure("invalid_payload")
    return data
# endregion contract


class ToolRouter:
    def __init__(self, owner, http, local, delivery_mcp=None):
        if delivery_mcp is not None and owner != "alice":
            raise ValueError("独立 MCP 课堂仅绑定 Alice")
        self.delivery_mcp = delivery_mcp
        self.key = KEYS[owner]
        self.http = http
        self.local = local

    async def call_tool(self, name, arguments):
        order = Order.model_validate(arguments)
        if name == "search_rules":
            return await self.local.call_tool(name, arguments)
        if name not in PATHS:
            raise ReadFailure("action_denied")
        if name == "query_delivery" and self.delivery_mcp is not None:
            try:
                reply = await self.delivery_mcp.call_tool(name, arguments)
                return CallToolResult(content=[], structured_content=delivery_payload(reply))
            except (ValueError, httpx.HTTPError) as exc:
                raise ReadFailure("invalid_tool_reply") from exc
        headers = {"Authorization": f"Bearer {self.key}"}
        wire.inject(headers)
        try:
            reply = await self.http.get(f"/{PATHS[name]}/{order.order_id}", headers=headers)
            reply.raise_for_status()
            data = reply.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ReadFailure("upstream_failure") from exc
        if not isinstance(data, dict):
            raise ReadFailure("invalid_payload")
        # 复用第七篇的严格结果检查。不要把 404、超时或坏 JSON 当成查空。
        return CallToolResult(content=[], structured_content=data)


@asynccontextmanager
async def routed(owner, java, *, delivery_mcp=None):
    async with (
        Client(make_server(owner, only=("search_rules",))) as local,
        httpx.AsyncClient(base_url=java, timeout=3, trust_env=False) as http,
    ):
        yield ToolRouter(owner, http, local, delivery_mcp)
