from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    order: str
    answer: str


def query(state: State):
    paid = state["order"] == "A17"
    return {"answer": "已扣款" if paid else "未知"}


builder = StateGraph(State)
builder.add_node("query", query)
builder.add_edge(START, "query")
builder.add_edge("query", END)
graph = builder.compile()
print(graph.invoke({"order": "A17", "answer": ""}))
