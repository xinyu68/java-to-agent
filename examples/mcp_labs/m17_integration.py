import asyncio
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field, ValidationError

if __package__:
    from .mid_local import local_http
else:
    from mid_local import local_http

orders = FastAPI()


@orders.get("/orders/{code}/delivery")
def delivery(code: str):
    # 模拟 Java DTO 的 JSON 形状。internalNote 仅供下游内部使用。
    values = {"A17": "PENDING", "D20": "SENT", "T30": "TIMEOUT"}
    return {"orderId": code, "deliveryState": values.get(code, "MISSING"),
            "internalNote": "课堂样本"}


class DeliveryDTO(BaseModel):
    order_id: str = Field(alias="orderId")
    state: Literal["PENDING", "SENT", "TIMEOUT", "MISSING"] = Field(alias="deliveryState")


def adapter(http):
    server = MCPServer("orders-bridge", log_level="WARNING")

    @server.tool()
    async def query_delivery(
        order_id: Annotated[str, Field(pattern=r"^[A-Z][0-9]{2}$")],
    ) -> dict[str, str]:
        """按订单号读取模拟发放状态。"""
        try:
            response = await http.get(f"/orders/{order_id}/delivery")
            response.raise_for_status()
            row = DeliveryDTO.model_validate_json(response.content)
        except (httpx.HTTPError, ValidationError) as exc:
            raise ToolError("发放记录不可用") from exc
        if row.order_id != order_id or row.state == "MISSING":
            raise ToolError("发放记录不可用")
        states = {"PENDING": "empty", "SENT": "sent", "TIMEOUT": "timeout"}
        return {"order_id": order_id, "status": states[row.state]}

    return server


async def main():
    async with local_http(lambda base: orders) as base:
        async with httpx.AsyncClient(base_url=base, timeout=3, trust_env=False) as http:
            async with Client(adapter(http)) as client:
                for code in ("A17", "D20", "T30", "N00"):
                    result = await client.call_tool("query_delivery", {"order_id": code})
                    print(code, "工具不可用" if result.is_error else result.structured_content)


if __name__ == "__main__":
    asyncio.run(main())
