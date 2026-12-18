from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph

call = {"name": "delivery", "args": {}, "id": "d1"}
history = [HumanMessage("之前的问题"), AIMessage("上一轮已结束"),
           HumanMessage("A17 怎么了"), AIMessage("", tool_calls=[call]),
           ToolMessage("empty", tool_call_id="d1")]


def latest_turn(messages):
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].type == "human":
            return messages[i:]
    return []


graph = StateGraph(MessagesState)
graph.add_node("reply", lambda s: {"messages": [AIMessage("未见发放")]})
graph.add_edge(START, "reply")
graph.add_edge("reply", END)
result = graph.compile().invoke({"messages": history})
print([m.type for m in latest_turn(result["messages"])])
print(len(result["messages"]))
