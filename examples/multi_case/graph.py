"""按订单拆工作，按输入顺序出报告。客户端通过闭包注入，不写入图状态。"""
from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from pydantic import BaseModel, ConfigDict, Field

from .team import first, inspect_order

OrderID = Annotated[str, Field(pattern=r"^[A-Z][0-9]{2}$")]


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    orders: list[OrderID] = Field(min_length=1, max_length=8)
    minute: int = Field(ge=0, le=59)


class State(TypedDict, total=False):
    orders: list[str]
    minute: int
    rows: Annotated[list[dict], add]
    reports: list[dict]


def dispatch(state):
    return [Send("investigate", {"order": order, "minute": state["minute"]})
            for order in dict.fromkeys(state["orders"])]


def merge(state):
    ids = dict.fromkeys(state["orders"])
    rows = {row["order"]: row for row in state["rows"]}
    if rows.keys() != ids.keys() or len(rows) != len(state["rows"]):
        raise ValueError("inconsistent_batch")
    return {"reports": [rows[key] for key in ids]}


def build(client, mode="team", pick=first, *, saver=None):
    async def investigate(job):
        result = await inspect_order(client, job["order"], job["minute"], mode, pick)
        return {"rows": [result]}

    graph = StateGraph(State)
    graph.add_conditional_edges(START, dispatch, ["investigate"])
    graph.add_node("investigate", investigate)
    graph.add_node("merge", merge)
    graph.add_edge("investigate", "merge")
    graph.add_edge("merge", END)
    return graph.compile(checkpointer=saver)


async def run(graph, batch):
    result = await graph.ainvoke(batch.model_dump(), {"max_concurrency": 3})
    return result["reports"]
