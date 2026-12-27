"""选修。验证 Deep Agents 的工具回执，再用独立的时间规则核对最终建议。"""
from dataclasses import dataclass

from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from langchain.agents.middleware import TodoListMiddleware
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langsmith import tracing_context

PATH = "/cases/A17.md"
SUGGESTION = "超过宽限期，转人工复核。"


# region facts
@dataclass(frozen=True)
class Receipt:
    paid: int = 0
    checked: int = 20
    grace: int = 15

    def note(self):
        if not 0 <= self.paid <= self.checked < 60 or self.grace < 0:
            raise ValueError("只演示同一小时内的有效时间")
        return (f"A17 · 10:{self.paid:02d} 已支付，10:{self.checked:02d} 仍无发放记录。"
                f"规则 A1 要求等 {self.grace} 分钟。")


def expected(facts):
    if facts.checked - facts.paid > facts.grace:
        return "超过宽限期，转人工复核。"
    return "仍在宽限期，稍后复查。"
# endregion facts


# region model
class Script(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self  # 决定由脚本给出，工具仍由框架执行。


def action(name, number, **args):
    return AIMessage(content="", tool_calls=[
        {"name": name, "args": args, "id": f"step-{number}"}
    ])


class Lead(Script):
    def _generate(self, messages, **kwargs):
        result = super()._generate(messages, **kwargs)
        previous = messages[-1]
        if isinstance(previous, ToolMessage) and previous.name == "read_file":
            if previous.status != "success":
                raise ValueError("读回失败")
            # 锁定版本的一行文件读回格式是行号说明、换行、原文。
            note = previous.content.partition("\n")[2]
            if not note:
                raise ValueError("未读到证据")
            result.generations[0].message = action(
                "task", 4, subagent_type="reviewer", description=note,
            )
        return result
# endregion model


# region build
def build(facts, *, suggestion=SUGGESTION, todos=True):
    reviewer = Script(responses=[AIMessage(content=suggestion)])
    lead = Lead(responses=[
        action("write_todos", 1, todos=[{"content": "复核 A17", "status": "in_progress"}]),
        action("write_file", 2, file_path=PATH, content=facts.note()),
        action("read_file", 3, file_path=PATH),
        AIMessage(content="缺少读回凭证"),  # Lead 仅在实际读回后才改为 task
        action("write_todos", 5, todos=[{"content": "复核 A17", "status": "completed"}]),
        AIMessage(content=suggestion),
    ])
    return create_deep_agent(
        model=lead, backend=StateBackend(),
        middleware=[TodoListMiddleware()] if todos else [],
        subagents=[{"name": "reviewer", "description": "只复核给定证据",
                    "system_prompt": "返回建议，不能建单。", "model": reviewer, "tools": []}],
    )
# endregion build


# region verify
def verify(facts, **options):
    with tracing_context(enabled=False):
        result = build(facts, **options).invoke(
            {"messages": [{"role": "user", "content": "整理 A17，交给复核员。"}]},
            {"recursion_limit": 20},
        )
    messages = result["messages"]
    calls = [call for m in messages if isinstance(m, AIMessage) for call in m.tool_calls]
    receipts = [m for m in messages if isinstance(m, ToolMessage)]
    names = ["write_todos", "write_file", "read_file", "task", "write_todos"]
    pairs = [(name, f"step-{n}") for n, name in enumerate(names, 1)]
    if ([(c["name"], c["id"]) for c in calls] != pairs
            or [(m.name, m.tool_call_id) for m in receipts] != pairs):
        raise ValueError("回执缺失或串单")
    errors = [m.tool_call_id for m in receipts if m.status != "success"]
    if errors:
        return f"回执失败 {errors}"
    note = receipts[2].content.partition("\n")[2]
    if (calls[1]["args"] != {"file_path": PATH, "content": facts.note()}
            or calls[2]["args"] != {"file_path": PATH} or note != facts.note()
            or calls[3]["args"] != {"subagent_type": "reviewer", "description": note}):
        return "证据未对齐"
    if result.get("todos") != [{"content": "复核 A17", "status": "completed"}]:
        return "待办未完成"
    reference = expected(facts)
    if receipts[3].content != reference or messages[-1].content != reference:
        return "5 条成功，拦截建议"
    return f"5 条成功，{reference}"
# endregion verify


if __name__ == "__main__":
    for case in (Receipt(), Receipt(paid=10), Receipt(checked=15), Receipt(checked=16),
                 Receipt(grace=30)):
        print(case.note(), verify(case))
    print("补正建议", verify(Receipt(paid=10), suggestion="仍在宽限期，稍后复查。"))
    print("缺待办中间件", verify(Receipt(), todos=False))
