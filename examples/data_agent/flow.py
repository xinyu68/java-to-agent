"""合成问数流程。精确匹配是教学基线，业务权限和修复次数由程序掌握。"""

import sqlite3
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from .metrics import describe
from .query import Query, proposal, read

# region mapping
QUESTION = "上月退款率为什么上升"
CONFIRMED = "按支付订单数算，按地区看上月，当月完成过退款就算"
FIELDS = {
    "支付订单": ("paid_order.tenant", "paid_order.oid", "paid_order.paid_on"),
    "地区": ("paid_order.region",),
    "完成退款": ("refund.tenant", "refund.oid", "refund.state", "refund.changed_on"),
}


def link(question):
    # 冻结观察日期为 2026-03-15。仅支持已确认的问法，避免错误猜测金额口径。
    if question == CONFIRMED:
        return {"candidate": proposal(), "fields": list(FIELDS.values())}
    return {"message": "按金额还是订单数？按哪个月归属，部分退款怎么算？"}
# endregion mapping


class State(TypedDict, total=False):
    candidate: dict
    rows: list
    message: str
    status: str
    trace: list[str]


# region nodes
def analyze(db, candidate, *, stale=False, timeout_ms=500, limit=4):
    def validate(state):
        try:
            Query.model_validate(state["candidate"])
        except ValidationError:
            return {"status": "rejected", "message": "指标、时间或范围未获允许",
                    "trace": ["rejected"]}
        return {"status": "ready", "trace": ["validated"]}

    def execute(state):
        trace = state["trace"]
        try:
            rows = read(db, state["candidate"], stale=stale and "repair" not in trace,
                        timeout_ms=timeout_ms, limit=limit)
        except sqlite3.OperationalError as error:
            if str(error) != "no such column: o.region_name" or "repair" in trace:
                raise
            return {"status": "stale", "trace": trace + ["old_column"]}
        except (TimeoutError, OverflowError, PermissionError) as error:
            return {"status": "stopped", "message": str(error), "trace": trace + ["stop"]}
        return {"status": "ok", "rows": rows, "trace": trace + ["read"]}

    def repair(state):
        return {"trace": state["trace"] + ["repair"]}

    def report(state):
        return {"message": describe(state["rows"]), "trace": state["trace"] + ["report"]}
# endregion nodes

    # region graph
    graph = StateGraph(State)
    for node in (validate, execute, repair, report):
        graph.add_node(node)
    graph.add_edge(START, "validate")
    graph.add_conditional_edges("validate", lambda s: s["status"],
                                {"ready": "execute", "rejected": END})
    graph.add_conditional_edges("execute", lambda s: s["status"],
                                {"ok": "report", "stale": "repair", "stopped": END})
    graph.add_edge("repair", "execute")
    graph.add_edge("report", END)
    return graph.compile().invoke({"candidate": candidate}, {"recursion_limit": 8})
    # endregion graph


def ask(db, question):
    linked = link(question)
    if "candidate" not in linked:
        return {"status": "clarify", "message": linked["message"], "trace": ["clarify"]}
    return analyze(db, linked["candidate"])
