import asyncio
from typing import Literal

from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order_id: str = Field(pattern=r"^[A-Z][0-9]{2}$")


class Delivery(BaseModel):
    order_id: str
    status: Literal["empty", "timeout", "sent"]


class DeliveryServer(MCPServer):
    async def list_tools(self):
        tools = await super().list_tools()
        for tool in tools:
            if tool.name == "query_delivery":
                tool.input_schema = Query.model_json_schema()
        return tools

    async def call_tool(self, name, arguments, context=None):
        if name == "query_delivery":
            try:
                arguments = Query.model_validate(arguments).model_dump()
            except ValidationError as exc:
                raise ToolError("请只传一个合法的 order_id") from exc
        return await super().call_tool(name, arguments, context)


server = DeliveryServer("delivery", log_level="WARNING")


@server.tool()
def query_delivery(order_id: str) -> Delivery:
    """读取当前用户有权查询的订单发放状态。"""
    rows = {"A17": "empty", "D20": "sent", "T30": "timeout"}
    if order_id not in rows:
        raise ToolError("订单不可用")
    return Delivery(order_id=order_id, status=rows[order_id])


async def main():
    async with Client(server) as client:
        tool = (await client.list_tools()).tools[0]
        print(tool.input_schema["additionalProperties"])
        print(tool.output_schema["properties"]["status"]["enum"])
        for args in [{"order_id": "A17"}, {"order_id": "a17"}, {"order_id": "A17", "owner": "bob"}]:
            result = await client.call_tool(tool.name, args)
            print(result.is_error, result.structured_content)


if __name__ == "__main__":
    asyncio.run(main())
