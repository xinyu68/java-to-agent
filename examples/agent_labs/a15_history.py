"""在生成上下文前，按同一条 AIMessage 的请求组核对工具结果。"""
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph

calls = [{"name": "payment", "args": {}, "id": "p1"},
         {"name": "delivery", "args": {}, "id": "d2"}]
history = [HumanMessage("之前的问题"), AIMessage("上一轮已结束"),
           HumanMessage("A17 怎么了"), AIMessage("", tool_calls=calls),
           ToolMessage("empty", tool_call_id="d2"),
           ToolMessage("paid", tool_call_id="p1")]


def latest_turn(messages):
    pending = set()
    seen = set()
    start = len(messages)
    for i, msg in enumerate(messages):
        if isinstance(msg, ToolMessage):
            if msg.tool_call_id not in pending:
                raise ValueError(f"重复或未请求的结果 {msg.tool_call_id}")
            pending.remove(msg.tool_call_id)
            continue
        if pending:
            raise ValueError(f"缺少结果 {sorted(pending)}")
        if isinstance(msg, HumanMessage):
            start = i
        if isinstance(msg, AIMessage):
            if msg.invalid_tool_calls:
                raise ValueError("无法解析的工具请求")
            ids = [call["id"] for call in msg.tool_calls]
            if any(not key or not key.strip() for key in ids) or len(ids) != len(set(ids)) or seen.intersection(ids):
                raise ValueError("请求编号为空或重复")
            pending = set(ids)
            seen.update(ids)
    if pending:
        raise ValueError(f"缺少结果 {sorted(pending)}")
    return messages[start:]


def reply(state):
    turn = latest_turn(state["messages"])
    results = {m.tool_call_id: m.content for m in turn if isinstance(m, ToolMessage)}
    text = "已付款，未见发放" if results == {"p1": "paid", "d2": "empty"} else "请复核"
    return {"messages": [AIMessage(text)]}


if __name__ == "__main__":
    graph = StateGraph(MessagesState)
    graph.add_node("reply", reply)
    graph.add_edge(START, "reply")
    graph.add_edge("reply", END)
    result = graph.compile().invoke({"messages": history})
    print([m.type for m in latest_turn(result["messages"])])
    print(result["messages"][-1].content, len(result["messages"]))
    for broken in (history[:-1], history[:-1] + [history[-2]]):
        try:
            latest_turn(broken)
        except ValueError as exc:
            print("停止发送", exc)
