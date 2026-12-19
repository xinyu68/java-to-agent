import asyncio
import re

from mcp import Client
from mcp.server import MCPServer

server = MCPServer("guide")


@server.prompt()
def analyze_order(order_id: str) -> str:
    """按固定格式组织排查任务。"""
    if not re.fullmatch(r"[A-Z][0-9]{2}", order_id):
        raise ValueError("订单号格式不正确")
    return f"核实订单 {order_id}。分列已知事实、待查项和建议。超时时保留未知。"


async def main():
    async with Client(server) as client:
        prompt = (await client.list_prompts()).prompts[0]
        arg = prompt.arguments[0]
        print(prompt.name, arg.name, arg.required)
        result = await client.get_prompt(prompt.name, {"order_id": "A17"})
        message = result.messages[0]
        print(message.role, message.content.text)


if __name__ == "__main__":
    asyncio.run(main())
