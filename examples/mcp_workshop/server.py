"""四个只读工具。教学实例在启动时绑定一个身份，不处理真实账户。"""
import asyncio
from typing import Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agent.domain import READS, execute


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order_id: str = Field(pattern=r"^[A-Z][0-9]{2}$")


class Result(Order):
    status: str


class Rule(Order):
    evidence: dict[str, str]


class OrderServer(MCPServer):
    """本服务的全部工具共用同一个严格输入契约。"""

    async def list_tools(self):
        tools = await super().list_tools()
        for item in tools:
            item.input_schema = Order.model_json_schema()
        return tools

    async def call_tool(self, name, arguments, context=None):
        try:
            data = Order.model_validate(arguments)
        except ValidationError as exc:
            raise ToolError("只接受 order_id，如 A17") from exc
        return await super().call_tool(name, data.model_dump(), context)


def make_server(owner: Literal["alice", "bob"] = "alice", *, only=READS, delay=0.0):
    if owner not in ("alice", "bob"):
        raise ValueError("未知课堂身份")
    server = OrderServer("order-lab", version="1.0", log_level="WARNING")

    def read(name, order_id):
        try:
            return execute(owner, order_id, name)
        except PermissionError as exc:
            raise ToolError("无可见记录") from exc

    def query_order(order_id: str) -> Result:
        """核实可见性，返回普通、预售或 not_found。"""
        return Result(order_id=order_id, status=read("query_order", order_id))

    def query_payment(order_id: str) -> Result:
        """读取扣款结果，paid 已扣款，unpaid 未支付，unknown 留待核实。"""
        return Result(order_id=order_id, status=read("query_payment", order_id))

    async def query_delivery(order_id: str) -> Result:
        """查询发放。empty 是成功但查空，timeout 是业务未知，sent 是已发放。"""
        if delay:
            await asyncio.sleep(delay)
        return Result(order_id=order_id, status=read("query_delivery", order_id))

    def search_rules(order_id: str) -> Rule:
        """按服务端核实的商品类型和可见范围检索到账规则。"""
        return Rule(order_id=order_id, evidence=read("search_rules", order_id))

    for fn in (query_order, query_payment, query_delivery, search_rules):
        if fn.__name__ in only:
            server.add_tool(fn, annotations=ToolAnnotations(read_only_hint=True))
    return server
