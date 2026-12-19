"""只检查批次安排，不在规划阶段调用工具。"""
from graphlib import CycleError, TopologicalSorter

PLAN = {
    "visible": (),
    "payment": ("visible",),
    "delivery": ("visible",),
    "decide": ("payment", "delivery"),
    "report": ("decide",),
}


def batches(plan):
    missing = {name for deps in plan.values() for name in deps if name not in plan}
    if missing:
        raise ValueError(f"缺少任务 {sorted(missing)}")
    graph = TopologicalSorter(plan)
    graph.prepare()
    rounds = []
    while graph.is_active():
        ready = sorted(graph.get_ready())
        rounds.append(ready)
        graph.done(*ready)  # 纸上推演，假设这一批全部完成
    return rounds


if __name__ == "__main__":
    for number, tasks in enumerate(batches(PLAN), 1):
        print(number, *tasks)
    for change in [{"report": ("decied",)}, {"visible": ("report",)}]:
        try:
            batches(PLAN | change)
        except CycleError:
            print("依赖成环")
        except ValueError as error:
            print(error)
