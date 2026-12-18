from langchain.agents import create_agent
from langchain.agents.middleware import before_model
from langchain.tools import tool
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage


@tool
def payment(order: str) -> str:
    """读取指定课堂订单的付款状态。"""
    return "paid" if order == "A17" else "unknown"


class Script(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self  # 回放预设消息，工具仍由框架执行


@before_model
def audit(state, runtime):
    print("本轮最后一条", state["messages"][-1].type)


call = {"name": "payment", "args": {"order": "A17"}, "id": "p1"}
model = Script(responses=[
    AIMessage(content="", tool_calls=[call]),
    AIMessage(content="已扣款"),
])
agent = create_agent(model, [payment], middleware=[audit])
result = agent.invoke({"messages": [{"role": "user", "content": "A17 付了吗"}]})
for message in result["messages"]:
    print(message.type, message.content or "请求工具")
