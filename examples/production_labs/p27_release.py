"""复用第九篇的单次切换规则和费用口径，增加租户、能力与发布版本约束。"""

from dataclasses import dataclass

from production_labs.p25_platform import identify
from try_gateway_trace import BEFORE, CUT, OK, Reply, invoice, timeline


# region plans
@dataclass(frozen=True)
class Plan:
    name: str
    candidates: tuple[str, ...]


FEATURES = {
    "core-1": {"stream", "schema"},
    "light-2": {"stream"},
    "standby-1": {"stream", "schema"},
}
OLD = Plan("stable", ("core-1", "standby-1"))
NEW = Plan("gray", ("light-2", "core-1", "standby-1"))


def routes(plan, principal):
    need = identify(principal).capability
    options = [name for name in plan.candidates if need in FEATURES[name]]
    if len(options) < 2:
        raise ValueError("实验策略要求两个合格候选")
    return tuple(options[:2])
# endregion plans


@dataclass(frozen=True)
class Request:
    task: str
    principal: str
    problem: str


CASES = (
    Request("O1", "desk-service", "ordinary"),
    Request("O2", "desk-service", "before"),
    Request("O3", "desk-service", "cut"),
    Request("B1", "eval-worker", "ordinary"),
    Request("B2", "eval-worker", "ordinary"),
)
BAD = Reply(200, "证据缺失", 150, (8, 1))
STRUCTURED = Reply(200, '{"evidence":"A17"}', 300, (12, 4))


# region pin
class Router:
    def __init__(self):
        self.plan = OLD
        self.active = {}
        self.finished = set()

    def begin(self, request):
        if request.task in self.active or request.task in self.finished:
            raise ValueError("任务已登记")
        plan = self.plan
        pair = routes(plan, request.principal)
        self.active[request.task] = (request, plan, pair)

    def finish(self, task):
        request, plan, pair = self.active.pop(task)
        self.finished.add(task)
        return resolve(request, plan, pair)
# endregion pin


# region resolve
def resolve(request, plan, pair):
    owner = identify(request.principal)
    normal = STRUCTURED if owner.capability == "schema" else OK
    candidate = BAD if pair[0] == "light-2" else normal
    primary = {"ordinary": candidate, "before": BEFORE, "cut": CUT}[request.problem]
    rows, text, status = timeline(request.task, primary, backup=normal)
    # 这里只给出示例用的短标签，不在计量记录里存原始消息。
    log = [{"model": pair[i], "fee": row[3], "outcome": (primary if i == 0 else normal).status}
           for i, row in enumerate(rows)]
    passed = status == "完成" and text == normal.delta
    return {"id": request.task, "owner": owner.name, "policy": plan.name, "attempts": log,
            "status": status, "has_content": bool(text), "ok": passed}
# endregion resolve


def replay(plan, cases=CASES):
    if len(cases) != len(CASES) or set(cases) != set(CASES):
        raise ValueError("不允许遗漏或重复题目")
    router = Router()
    router.plan = plan
    results = []
    for case in cases:
        router.begin(case)
        results.append(router.finish(case.task))
    bills = {}
    for owner in ("online", "batch"):
        logs = []
        for row in results:
            if row["owner"] == owner:
                tries = [(row["id"], a["model"], None, a["fee"]) for a in row["attempts"]]
                logs.append((tries, "", "完成" if row["ok"] else "未通过"))
        bills[owner] = invoice(logs)
    attempts = [a for row in results for a in row["attempts"]]
    return {"version": plan.name, "tasks": len(results),
            "passed": sum(row["ok"] for row in results),
            "completed": sum(row["status"] == "完成" for row in results),
            "attempts": len(attempts),
            "failed_attempts": sum(a["outcome"] != 200 for a in attempts),
            "bills": bills, "cases": results}


# region rollback
def rollback():
    router = Router()
    router.plan = NEW
    router.begin(Request("A", "desk-service", "ordinary"))
    router.plan = OLD
    router.begin(Request("B", "desk-service", "ordinary"))
    return [router.finish(key) for key in ("A", "B")]
# endregion rollback
