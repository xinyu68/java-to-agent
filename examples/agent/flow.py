"""LangGraph 外层约束业务流程，内层循环只选择读取动作。"""
import sqlite3
from contextlib import closing
from operator import add
from time import perf_counter
from typing import Annotated, TypedDict

from langchain_core.runnables import RunnableLambda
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


def bind_target(path, task, order):
    """先固定任务的业务目标，恢复时允许重复绑定同一订单。"""
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS ticket_targets(task TEXT PRIMARY KEY, order_id TEXT NOT NULL)")
        db.execute("INSERT INTO ticket_targets VALUES (?, ?) ON CONFLICT(task) DO NOTHING", (task, order))
        original, = db.execute("SELECT order_id FROM ticket_targets WHERE task = ?", (task,)).fetchone()
        if original != order:
            raise ValueError("任务对应的订单冲突")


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

    # region approval
    def approval(s):
        decision = interrupt({"order": s["order"], "rule": s["facts"]["search_rules"]})
        status = {"approve": "approved", "cancel": "cancelled"}.get(decision, "rejected")
        return {"status": status, **event("approval", status=status, previous=s["facts"]["query_delivery"])}

    def request_delivery(s):
        # 不让旧值冒充新证据。复核与初查走同一个读取器。
        facts = {k: v for k, v in s["facts"].items() if k != "query_delivery"}
        return {**s, "action": "query_delivery", "facts": facts}

    def check_delivery(update):
        facts = update["facts"]
        if facts["query_delivery"] != "empty":
            return {"status": "stale", "facts": facts, **event("recheck", delivery=facts["query_delivery"])}
        return {"facts": facts}

    def ticket(s):
        bind_target(path, s["task"], s["order"])
        writer(path, s["task"])
        return {"status": "ticketed", **event("ticket", status="ticketed", rechecked=s["facts"]["query_delivery"])}
    # endregion approval

    graph = StateGraph(Case)
    reader = observe if observer is None else observer
    graph.add_node("observe", reader)
    # 同步本地读取与异步 MCP 读取均可复用这条链。审批后的核验不经过模型选路。
    graph.add_node("recheck", RunnableLambda(request_delivery) | RunnableLambda(reader) | RunnableLambda(check_delivery))
    for node in (plan, assess, approval, ticket):
        graph.add_node(node)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", lambda s:
                                "assess" if s["action"] in ("finish", "stop") else "observe")
    graph.add_edge("observe", "plan")
    graph.add_conditional_edges("assess", lambda s: "approval" if s["status"] == "review" else END)
    graph.add_conditional_edges("approval", lambda s: "recheck" if s["status"] == "approved" else END)
    graph.add_conditional_edges("recheck", lambda s: "ticket" if s["status"] == "approved" else END)
    graph.add_edge("ticket", END)
    return graph.compile(checkpointer=saver)


def config(task):
    return {"configurable": {"thread_id": task}, "recursion_limit": 18}


def initial(task, owner, order, minute):
    return {"task": task, "owner": owner, "order": order, "minute": minute,
            "facts": {}, "status": "running"}
