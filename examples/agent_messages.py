from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, MessagesState, StateGraph

model = FakeListChatModel(responses=["已扣款"])


def reply(state):
    return {"messages": [model.invoke(state["messages"])]}


builder = StateGraph(MessagesState)
builder.add_node("reply", reply)
builder.add_edge(START, "reply")
builder.add_edge("reply", END)
graph = builder.compile()
for part in graph.stream({"messages": [HumanMessage("A17")]},
                         stream_mode="messages", version="v2"):
    chunk, meta = part["data"]
    if chunk.content:
        print(meta["langgraph_node"], chunk.content)
