from agent.bench import compare, grade
from agent.domain import Run, choices


def count_choices(run):
    """用动态策略还原候选数。只对已通过核验的动态轨迹使用。"""
    prefix = {}
    multi = 0
    for tool in run.calls:
        allowed = choices(prefix)
        if tool not in allowed:
            raise ValueError("轨迹与当前选路约束不符")
        multi += int(len(allowed) > 1)
        prefix[tool] = run.facts[tool]
    return multi


if __name__ == "__main__":
    rows = list(compare())
    for case, runs in rows:
        print(case[1], case[2], case[3], [len(run.calls) for run in runs])
    for i, version in enumerate(("固定流程", "脚本选路", "LangGraph 脚本选路")):
        passed = sum(grade(runs[i], case) for case, runs in rows)
        calls = sum(len(runs[i].calls) for case, runs in rows)
        print(version, f"{passed}/{len(rows)}", "读取", calls)
        if i > 0 and passed == len(rows):
            multi = sum(count_choices(runs[i]) for _, runs in rows)
            print("多候选轮次", f"{multi}/{calls}")

    case, runs = next(row for row in rows if row[0][1] == "T30")
    original = runs[2]
    for delivery in ("timeout", "empty", "sent"):
        facts = {**original.facts, "query_delivery": delivery}
        print("T30", delivery, grade(Run(original.status, facts, original.calls), case))
    swapped = ["query_order", "query_delivery", "query_payment"]
    print("交换支付与发放", grade(Run(original.status, original.facts, swapped), case))
