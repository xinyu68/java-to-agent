"""规划器只提名只读动作，身份与订单由执行器绑定。"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Action = Literal["query_order", "query_payment", "query_delivery"]
ROWS = {"A17": ("普通", "paid", "empty"), "T30": ("普通", "paid", "timeout"),
        "U50": ("普通", "unpaid", "empty")}


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actions: list[Action] = Field(min_length=3, max_length=3)


def planner(prefer_delivery=False):
    actions = ["query_payment", "query_delivery"]
    if prefer_delivery:
        actions.reverse()
    return {"actions": ["query_order", *actions]}


def execute(order, proposal, *, trace=None):
    actions = Plan.model_validate(proposal).actions
    if len(set(actions)) != 3 or actions[0] != "query_order":
        raise ValueError("顺序或覆盖范围有误")
    # ROWS 模拟已按 Alice 的身份过滤的查询视图。
    row = ROWS.get(order)
    if row is None:
        if trace is not None:
            trace.append("读取 query_order")
        return {"query_order": "not_found"}
    readers = {
        "query_order": lambda: row[0],
        "query_payment": lambda: row[1],
        "query_delivery": lambda: row[2],
    }
    # region follow
    facts = {}
    for name in actions:
        if name == "query_delivery" and facts.get("query_payment") == "unpaid":
            if trace is not None:
                trace.append("跳过 query_delivery")
            continue
        facts[name] = readers[name]()
        if trace is not None:
            trace.append(f"读取 {name}")
    return facts
    # endregion follow


if __name__ == "__main__":
    print(execute("A17", planner()))
    print(execute("T30", planner(prefer_delivery=True)))
    print(execute("B01", planner()))
    for bad in [
        planner() | {"owner": "bob"},
        {"actions": ["query_order", "query_payment", "query_payment"]},
    ]:
        try:
            execute("A17", bad)
        except ValidationError as error:
            print(error.errors()[0]["type"])
        except ValueError as error:
            print(error)
    for delivery_first in (False, True):
        log = []
        result = execute("U50", planner(delivery_first), trace=log)
        print(" → ".join(log), result["query_payment"])
