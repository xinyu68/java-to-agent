"""每笔订单一份任务，先去重，再按首次出现顺序汇总。"""
import asyncio
from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send


class State(TypedDict, total=False):
    orders: list[str]
    rows: Annotated[list[tuple[str, str]], add]
    report: list[tuple[str, str]]


def split(state):
    return [Send("check", {"order": key}) for key in dict.fromkeys(state["orders"])]


async def check(job):
    order = job["order"]
    await asyncio.sleep(0.02 if order == "A17" else 0)
    return {"rows": [(order, {"A17": "empty", "T30": "timeout"}[order])]}


def join(state):
    rows = dict(state["rows"])
    ids = dict.fromkeys(state["orders"])
    if len(rows) != len(state["rows"]) or rows.keys() != ids.keys():
        raise ValueError("重复、遗漏或出现意外订单")
    return {"report": [(key, rows[key]) for key in ids]}


async def main():
    graph = StateGraph(State)
    graph.add_conditional_edges(START, split, ["check"])
    graph.add_node("check", check)
    graph.add_node("join", join)
    graph.add_edge("check", "join")
    graph.add_edge("join", END)
    result = await graph.compile().ainvoke(
        {"orders": ["A17", "T30", "A17"]}, {"max_concurrency": 2})
    print(result["report"])


if __name__ == "__main__":
    asyncio.run(main())
