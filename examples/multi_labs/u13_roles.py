"""按任务分发最少信息。假设 Alice 的读取权限已经核实。"""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Case:
    order: str
    kind: str
    payment: str
    delivery: str
    private_note: str


NEEDS = {
    "trade": ("order", "payment", "delivery"),
    "policy": ("kind",),
}
ALLOWED = {
    "trade": {"query_payment", "query_delivery"},
    "policy": {"search_rules"},
}


def brief(role, case):
    source = asdict(case)
    return {key: source[key] for key in NEEDS[role]}


def run(role, task, action):
    if action not in ALLOWED.get(role, set()):
        raise PermissionError("action_denied")
    if action == "search_rules":
        return {"普通": "A1", "预售": "A2"}.get(task["kind"])
    return task[{"query_payment": "payment", "query_delivery": "delivery"}[action]]


if __name__ == "__main__":
    case = Case("P40", "预售", "paid", "empty", "仅对受理人可见")
    trade = brief("trade", case)
    policy = brief("policy", case)
    print(trade, run("trade", trade, "query_delivery"))
    print(policy, run("policy", policy, "search_rules"))
    try:
        run("policy", policy, "query_payment")
    except PermissionError as error:
        print(error)
