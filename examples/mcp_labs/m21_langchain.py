"""限制工具范围，再用 LangChain 的脚本模型回放两轮真实工具调用。"""
import asyncio

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import StructuredTool
from mcp import Client

from agent_labs.a09_langchain import Script
from mcp_workshop.local import endpoint
from mcp_workshop.reader import discover, read
from mcp_workshop.server import Order, make_server


# region adapter
async def delivery_tool(client, *, bound_order=None):
    if "query_delivery" not in await discover(client):
        raise LookupError("缺少发放工具")

    async def lookup(order_id: str):
        if bound_order is not None and order_id != bound_order:
            raise PermissionError("与本次订单不符")
        return await read(client, "query_delivery", order_id)

    return StructuredTool.from_function(
        coroutine=lookup, name="query_delivery", args_schema=Order,
        description="查询发放记录。超时时不能断定没有发放。",
    )
# endregion adapter


# region cycle
def checked_reply(messages, order):
    if len(messages) != 4:
        return "拦截"
    _, request, receipt, answer = messages
    if not isinstance(request, AIMessage) or len(request.tool_calls) != 1 or request.invalid_tool_calls:
        return "拦截"
    call, = request.tool_calls
    if (call["name"] != "query_delivery" or call["args"] != {"order_id": order}
            or not call.get("id") or not isinstance(receipt, ToolMessage)
            or receipt.name != call["name"] or receipt.tool_call_id != call["id"]
            or receipt.status != "success" or not isinstance(receipt.content, str)
            or not isinstance(answer, AIMessage) or answer.tool_calls or answer.invalid_tool_calls):
        return "拦截"
    expected = {"sent": "已发放", "empty": "暂未查到记录", "timeout": "状态未知"}
    text = expected.get(receipt.content)
    return text if text and text == answer.content else "拦截"


async def replay(client, order, conclusion):
    advertised = []

    class Playback(Script):
        def bind_tools(self, tools, **kwargs):
            advertised.append([t.name for t in tools])
            return self

    tool = await delivery_tool(client, bound_order=order)
    proposal = {"name": tool.name, "args": {"order_id": order}, "id": "d7"}
    model = Playback(responses=[
        AIMessage(content="", tool_calls=[proposal]), AIMessage(content=conclusion),
    ])
    agent = create_agent(model, tools=[tool])
    result = await agent.ainvoke({"messages": [HumanMessage(f"{order} 发放了吗")]},
                                config={"recursion_limit": 8})
    messages = result["messages"]
    return advertised, messages, checked_reply(messages, order)
# endregion cycle


async def main():
    async with endpoint(make_server()) as url, Client(url) as client:
        tool = await delivery_tool(client)
        for order_id in ("A17", "T30"):
            print(tool.name, order_id, await tool.ainvoke({"order_id": order_id}))
        for conclusion in ("未发放", "状态未知"):
            offered, history, verdict = await replay(client, "T30", conclusion)
            receipt = history[2]
            print(offered[0], receipt.tool_call_id, receipt.content, conclusion, "→", verdict)


if __name__ == "__main__":
    asyncio.run(main())
