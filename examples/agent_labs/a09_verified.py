"""一问一查的约束。只把支付工具的观察当作扣款结论的依据。"""
# region tool
from dataclasses import dataclass

from langchain.agents import create_agent
from langchain.agents.middleware import after_model
from langchain.tools import ToolRuntime, tool
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult


@dataclass(frozen=True)
class Scope:
    order: str


@tool
def payment(runtime: ToolRuntime[Scope]) -> str:
    """查询本次绑定订单的支付状态，无需填写参数。"""
    return "paid" if runtime.context.order == "A17" else "unknown"
# endregion tool


# region model
class Reader(BaseChatModel):
    fixed: bool = False

    @property
    def _llm_type(self):
        return "local-reader"

    def bind_tools(self, tools, **kwargs):
        if [t.name for t in tools] != ["payment"]:
            raise ValueError("只支持付款查询")
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last = messages[-1]
        if isinstance(last, ToolMessage):
            text = "已扣款" if self.fixed or last.content == "paid" else "状态未知"
            reply = AIMessage(content=text)
        else:
            call = {"name": "payment", "args": {}, "id": "p1"}
            reply = AIMessage(content="", tool_calls=[call])
        return ChatResult(generations=[ChatGeneration(message=reply)])
# endregion model


# region check
def valid_call(message):
    if not isinstance(message, AIMessage) or message.invalid_tool_calls or len(message.tool_calls) != 1:
        return False
    call, = message.tool_calls
    return (call["name"] == "payment" and call["args"] == {}
            and isinstance(call.get("id"), str) and bool(call["id"].strip()))


@after_model
def guard(state, runtime):
    messages = state["messages"]
    reply = messages[-1]
    if len(messages) == 2 and valid_call(reply):
        return
    if (len(messages) == 4 and isinstance(reply, AIMessage)
            and not reply.tool_calls and not reply.invalid_tool_calls):
        return
    raise ValueError("只允许一次无参数付款查询，再回答一次")


def verify(messages):
    if len(messages) != 4:
        return "拦截"
    user, proposal, result, final = messages
    if not isinstance(user, HumanMessage) or not valid_call(proposal):
        return "拦截"
    if (not isinstance(result, ToolMessage) or result.status != "success"
            or result.name != "payment" or result.tool_call_id != proposal.tool_calls[0]["id"]):
        return "拦截"
    if (not isinstance(final, AIMessage) or final.tool_calls or final.invalid_tool_calls
            or not isinstance(result.content, str)):
        return "拦截"
    expected = {"paid": "已扣款", "unknown": "状态未知"}.get(result.content)
    return expected if expected and final.content == expected else "拦截"
# endregion check


# region run
def ask(model, order):
    agent = create_agent(
        model, tools=[payment], context_schema=Scope, middleware=[guard],
        system_prompt="先调用一次 payment。paid 只回答已扣款，unknown 只回答状态未知。",
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "这笔订单扣款了吗"}]},
        context=Scope(order), config={"recursion_limit": 8},
    )
    history = result["messages"]
    return verify(history), history


if __name__ == "__main__":
    for code, fixed in [("B01", True), ("A17", False), ("B01", False)]:
        checked, history = ask(Reader(fixed=fixed), code)
        receipt, final = history[-2:]
        print(code, receipt.tool_call_id, receipt.content, final.content, "→", checked)
# endregion run
