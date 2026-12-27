"""真实的 LangChain 调用环，模型决策由本地脚本替代。"""
from collections.abc import Callable

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

ROWS = {"P40": "预售 paid empty", "A17": "普通 paid empty", "T30": "普通 paid timeout"}


class Offline(BaseChatModel):
    first: str
    charge: Callable[[str], int]

    @property
    def _llm_type(self):
        return "offline-lesson"

    def bind_tools(self, tools, **kwargs):
        return self  # 模拟器已经知道工具名

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        left = self.charge(self.first)
        last = messages[-1]
        if last.type == "human":
            action = self.first
        elif last.name == "trade" and last.content in {"普通 paid empty", "预售 paid empty"}:
            action = "policy" if left else None
        else:
            action = None
        if action:
            call = {"name": action, "args": {}, "id": f"step-{len(messages)}"}
            reply = AIMessage(content="", tool_calls=[call])
        elif last.name == "policy":
            status = {"A1": "review", "A2": "presale",
                      "缺规则": "missing_rule"}.get(last.content, "unknown")
            reply = AIMessage(content=status)
        elif last.name == "trade":
            reply = AIMessage(content="missing_rule" if last.content.endswith(" empty") else "unknown")
        else:
            reply = AIMessage(content=last.content)  # 子智能体只交回观察
        return ChatResult(generations=[ChatGeneration(message=reply)])


def investigate(order, limit=7, *, trace=None):
    # 这个顺序脚本至少要经过父决策、交易子任务两次和父答复。
    if type(limit) is not int or limit < 4:
        raise ValueError("不足以核实交易")
    events = [] if trace is None else trace
    remaining = limit

    def charge(first):
        nonlocal remaining
        if remaining < 1:
            raise RuntimeError("模型额度耗尽")
        remaining -= 1
        events.append(("model", first, remaining))
        return remaining

    row = ROWS[order]  # 入口已确认可见，样本均在 10:20 调查
    kind = row.split()[0]

    @tool
    def read_trade() -> str:
        """读取这笔订单的类型、付款状态和发放状态。"""
        events.append(("tool", "read_trade", remaining))
        return row

    @tool
    def read_rule() -> str:
        """按商品类型读取适用条款编号。"""
        events.append(("tool", "read_rule", remaining))
        return {"普通": "A1", "预售": "A2"}[kind]

    def delegate(reader, question):
        worker = create_agent(Offline(first=reader.name, charge=charge), [reader])
        result = worker.invoke({"messages": [("user", question)]})
        return result["messages"][-1].content

    @tool
    def trade() -> str:
        """委派交易调查。"""
        return delegate(read_trade, "核实交易")

    # region reserve
    @tool
    def policy() -> str:
        """委派规则核对。"""
        if remaining < 2 + 1:
            events.append(("skip", "read_rule", remaining))
            return "缺规则"
        return delegate(read_rule, "查适用条款")
    # endregion reserve

    main = create_agent(Offline(first="trade", charge=charge), [trade, policy])
    messages = main.invoke({"messages": [("user", "核查到账情况")]})["messages"]
    evidence = [(m.name, m.content) for m in messages if m.type == "tool"]
    return evidence, messages[-1].content


if __name__ == "__main__":
    for key in ROWS:
        print(key, *investigate(key))
    for cap in (6, 7):
        log = []
        _, status = investigate("P40", cap, trace=log)
        readers = [name for kind, name, left in log if kind == "tool"]
        print("额度", cap, "余额", log[-1][2], readers, status)
