"""对照手写循环和 create_agent。模型只回放两条固定消息，工具真实执行。"""
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage


@tool
def payment(order: str) -> str:
    """读取指定教学订单的付款状态。"""
    return "paid" if order == "A17" else "unknown"


class Script(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self  # 固定回放，无需请求外部模型


def script(order):
    call = {"name": "payment", "args": {"order": order}, "id": "p1"}
    return Script(responses=[
        AIMessage(content="", tool_calls=[call]),
        AIMessage(content="已扣款"),
    ])


def manual(order):
    model = script(order)
    history = [HumanMessage(content=f"{order} 付了吗")]
    for _ in range(2):
        reply = model.invoke(history)
        history.append(reply)
        if not reply.tool_calls:
            return history
        call, = reply.tool_calls
        if call["name"] != "payment" or call["args"] != {"order": order}:
            raise ValueError("只查询本次订单")
        history.append(payment.invoke(call))
    raise ValueError("未按约定结束")


def automatic(order):
    agent = create_agent(script(order), tools=[payment])
    question = HumanMessage(content=f"{order} 付了吗")
    result = agent.invoke({"messages": [question]}, config={"recursion_limit": 8})
    return result["messages"]


if __name__ == "__main__":
    for order in ("A17", "B01"):
        for run in (manual, automatic):
            human, proposal, receipt, final = run(order)
            call, = proposal.tool_calls
            print(order, run.__name__, call["id"], receipt.tool_call_id,
                  receipt.content, final.content)
