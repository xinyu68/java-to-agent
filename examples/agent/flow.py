"""LangGraph 外层约束业务流程，内层循环只选择读取动作。"""
import sqlite3
from contextlib import closing
from operator import add
from time import perf_counter
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .domain import choices, execute, verdict


class Case(TypedDict, total=False):
    task: str
    owner: str
    order: str
    minute: int
    facts: dict
    action: str
    status: str
    events: Annotated[list[dict], add]


def write_once(path, task):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS tickets(task TEXT PRIMARY KEY)")
        db.execute("INSERT INTO tickets VALUES (?) ON CONFLICT(task) DO NOTHING", (task,))


def event(kind, **fields):
    return {"events": [{"kind": kind, **fields}]}


def build(saver, path, choose=None, writer=write_once, *, observer=None):
    def plan(s):
        allowed = choices(s["facts"])
        if not allowed:
            return {"action": "finish"}
        if len(s["facts"]) >= 4:
            return {"action": "stop"}
        # 在线实验只把合成证据和允许的工具名发给选择器。
        action = choose(allowed, s["facts"]) if choose else allowed[0]
        if action not in allowed:
            return {"action": "stop"}
        return {"action": action, **event("plan", name=action)}

    def observe(s):
        start = perf_counter()
        name = s["action"]
        value = execute(s["owner"], s["order"], name)
        ms = round((perf_counter() - start) * 1000, 3)
        return {"facts": {**s["facts"], name: value}, **event("tool", name=name, ms=ms)}

    def assess(s):
        status = "blocked" if s["action"] == "stop" else verdict(s["facts"], s["minute"])
        return {"status": status, **event("decision", status=status)}

    def approval(s):
        decision = interrupt({"order": s["order"], "rule": s["facts"]["search_rules"]})
        status = {"approve": "approved", "cancel": "cancelled"}.get(decision, "rejected")
        return {"status": status, **event("approval", status=status)}

    def ticket(s):
        writer(path, s["task"])
        return {"status": "ticketed", **event("ticket", status="ticketed")}

    graph = StateGraph(Case)
    graph.add_node("observe", observe if observer is None else observer)
    for node in (plan, assess, approval, ticket):
        graph.add_node(node)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", lambda s:
                                "assess" if s["action"] in ("finish", "stop") else "observe")
    graph.add_edge("observe", "plan")
    graph.add_conditional_edges("assess", lambda s: "approval" if s["status"] == "review" else END)
    graph.add_conditional_edges("approval", lambda s: "ticket" if s["status"] == "approved" else END)
    graph.add_edge("ticket", END)
    return graph.compile(checkpointer=saver)


def config(task):
    return {"configurable": {"thread_id": task}, "recursion_limit": 18}


def initial(task, owner, order, minute):
    return {"task": task, "owner": owner, "order": order, "minute": minute,
            "facts": {}, "status": "running"}
