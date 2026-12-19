"""真实的 LangChain 调用环，模型决策由本地脚本替代。"""
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

ROWS = {"P40": "预售 paid empty", "A17": "普通 paid empty", "T30": "普通 paid timeout"}


class Offline(BaseChatModel):
    first: str

    @property
    def _llm_type(self):
        return "offline-lesson"

    def bind_tools(self, tools, **kwargs):
        return self  # 模拟器已经知道工具名

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        last = messages[-1]
        if last.type == "human":
            action = self.first
        elif last.name == "trade" and last.content in {"普通 paid empty", "预售 paid empty"}:
            action = "policy"
        else:
            action = None
        if action:
            call = {"name": action, "args": {}, "id": f"step-{len(messages)}"}
            reply = AIMessage(content="", tool_calls=[call])
        elif last.name == "policy":
            status = {"A1": "review", "A2": "presale"}.get(last.content, "unknown")
            reply = AIMessage(content=status)
        elif last.name == "trade":
            reply = AIMessage(content="unknown")
        else:
            reply = AIMessage(content=last.content)  # 子智能体只交回观察
        return ChatResult(generations=[ChatGeneration(message=reply)])


def investigate(order):
    row = ROWS[order]  # 入口已确认可见，样本均在 10:20 调查
    kind = row.split()[0]

    @tool
    def read_trade() -> str:
        """读取这笔订单的类型、付款状态和发放状态。"""
        return row

    @tool
    def read_rule() -> str:
        """按商品类型读取适用条款编号。"""
        return {"普通": "A1", "预售": "A2"}[kind]

    def delegate(reader, question):
        worker = create_agent(Offline(first=reader.name), [reader])
        result = worker.invoke({"messages": [("user", question)]})
        return result["messages"][-1].content

    @tool
    def trade() -> str:
        """委派交易调查。"""
        return delegate(read_trade, "核实交易")

    @tool
    def policy() -> str:
        """委派规则核对。"""
        return delegate(read_rule, "查适用条款")

    main = create_agent(Offline(first="trade"), [trade, policy])
    messages = main.invoke({"messages": [("user", "核查到账情况")]})["messages"]
    evidence = [(m.name, m.content) for m in messages if m.type == "tool"]
    return evidence, messages[-1].content


if __name__ == "__main__":
    for key in ROWS:
        print(key, *investigate(key))
