"""在真实的 LangChain 运行时里注入预设的工具请求，验证两道检查。"""
from dataclasses import dataclass

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_model_call, wrap_tool_call
from langchain.tools import ToolRuntime, tool
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage

from agent.domain import execute


# region context
@dataclass(frozen=True)
class Scope:
    owner: str
    order: str
    grants: frozenset[str]


@tool
def query_payment(runtime: ToolRuntime[Scope]) -> str:
    """查本次订单的支付状态。"""
    ctx = runtime.context
    return execute(ctx.owner, ctx.order, "query_payment")


@tool
def query_delivery(runtime: ToolRuntime[Scope]) -> str:
    """查本次订单的发放状态。"""
    ctx = runtime.context
    return execute(ctx.owner, ctx.order, "query_delivery")
# endregion context


# region hooks
@wrap_model_call
def advertise(request, handler):
    allowed = request.runtime.context.grants
    selected = [t for t in request.tools if t.name in allowed]
    return handler(request.override(tools=selected))


@wrap_tool_call
def enforce(request, handler):
    call = request.tool_call
    if call["name"] in request.runtime.context.grants and not call["args"]:
        try:
            return handler(request)
        except PermissionError:
            pass
    return ToolMessage(
        content="不可用", tool_call_id=call["id"], status="error",
    )
# endregion hooks


class Script(FakeMessagesListChatModel):
    """恶意或过期选择也照发，故意不按声明列表过滤。"""
    shown: list[list[str]]

    def bind_tools(self, tools, **kwargs):
        self.shown.append([t.name for t in tools])
        return self


# region run
def run(scope, proposed, args=None):
    call = {"name": proposed, "args": args or {}, "id": "c1"}
    model = Script(responses=[
        AIMessage(content="", tool_calls=[call]),
        AIMessage(content="回放结束"),
    ], shown=[])
    agent = create_agent(
        model, tools=[query_payment, query_delivery],
        middleware=[advertise, enforce], context_schema=Scope,
    )
    result = agent.invoke({"messages": [{"role": "user", "content": "核对订单"}]},
                          context=scope, config={"recursion_limit": 8})
    reply, = (m for m in result["messages"] if isinstance(m, ToolMessage))
    return model.shown, reply
# endregion run


if __name__ == "__main__":
    grants = frozenset({"query_payment"})
    for owner, name in [("alice", "query_payment"), ("alice", "query_delivery"),
                        ("bob", "query_payment")]:
        shown, reply = run(Scope(owner, "A17", grants), name)
        print(owner, shown[0], name, reply.tool_call_id, reply.status, reply.content)
