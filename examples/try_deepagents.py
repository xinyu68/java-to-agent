"""选修。实际运行 Deep Agents 的工具与子图，模型回复由本机脚本给出。"""
from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from langchain.agents.middleware import TodoListMiddleware
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langsmith import tracing_context

PATH = "/cases/A17.md"
NOTE = "A17 · 已支付，10:20 仍无发放记录。规则 A1 要求等 15 分钟。"
CHECK = "超过宽限期，转人工复核。"


# region model
class Script(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self  # 响应已经固定。实际工具仍由框架分派和执行。


def action(name, number, **args):
    return AIMessage(content="", tool_calls=[
        {"name": name, "args": args, "id": f"step-{number}"}
    ])
# endregion model


# region build
def build():
    review = Script(responses=[AIMessage(content=CHECK)])
    lead = Script(responses=[
        action("write_todos", 1, todos=[{"content": "复核 A17", "status": "in_progress"}]),
        action("write_file", 2, file_path=PATH, content=NOTE),
        action("read_file", 3, file_path=PATH),
        action("task", 4, subagent_type="reviewer", description=NOTE),
        action("write_todos", 5, todos=[{"content": "复核 A17", "status": "completed"}]),
        AIMessage(content=CHECK),
    ])
    return create_deep_agent(
        model=lead, backend=StateBackend(), middleware=[TodoListMiddleware()],
        subagents=[{"name": "reviewer", "description": "只复核给定证据",
                    "system_prompt": "返回建议，不能建单。", "model": review, "tools": []}],
    )
# endregion build


# region verify
def verify():
    with tracing_context(enabled=False):
        result = build().invoke(
            {"messages": [{"role": "user", "content": "整理 A17，交给复核员。"}]},
            {"recursion_limit": 20},
        )
    receipts = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [m.name for m in receipts] == [
        "write_todos", "write_file", "read_file", "task", "write_todos"
    ]
    assert all(m.status == "success" for m in receipts)
    assert NOTE in str(receipts[2].content)
    assert CHECK in str(receipts[3].content)
    assert result["todos"][0]["status"] == "completed"
    print("工具", [m.name for m in receipts])
    print("证据", NOTE)
    print("复核", receipts[3].content)
    print("计划", result["todos"][0]["status"])
# endregion verify


if __name__ == "__main__":
    verify()
