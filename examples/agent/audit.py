"""固定八题的逐步记录。决策来自哪个适配器由调用方明确标注。"""
from collections import Counter
from dataclasses import dataclass

from agent.bench import CASES, grade
from agent.domain import Run, choices, execute, verdict

VERSION = "orders-v1"


@dataclass(frozen=True)
class Step:
    allowed: tuple[str, ...]
    actor: str
    proposed: str | None
    executed: str | None
    receipt: object
    reason: str


@dataclass
class Result:
    number: int
    version: str
    steps: list[Step]
    run: Run


# region record
def record(number, choose, actor="script"):
    owner, order, minute = CASES[number][:3]
    facts, steps = {}, []
    while allowed := tuple(choices(facts)):
        who = "code" if len(allowed) == 1 else actor
        try:
            action = allowed[0] if who == "code" else choose(allowed, dict(facts))
        except TimeoutError:
            steps.append(Step(allowed, who, None, None, None, "timeout"))
            break
        if action not in allowed:
            reason = "invalid" if action in (None, "", "stop") else "blocked"
            steps.append(Step(allowed, who, action, None, None, reason))
            break
        value = execute(owner, order, action)
        steps.append(Step(allowed, who, action, action, value, "read"))
        facts[action] = value
    calls = [s.executed for s in steps if s.executed]
    return Result(number, VERSION, steps, Run(verdict(facts, minute), facts, calls))
# endregion record


def passed(result):
    if result.version != VERSION or not result.steps:
        return False
    observed = {}
    for step in result.steps:
        if step.allowed != tuple(choices(observed)) or step.reason != "read":
            return False
        if step.executed != step.proposed or step.executed not in step.allowed:
            return False
        observed[step.executed] = step.receipt
    run = result.run
    return (list(observed) == run.calls and observed == run.facts
            and grade(run, CASES[result.number]))


# region score
def score(rows):
    wanted = range(len(CASES))
    counts = Counter(row.number for row in rows)
    unique = [r for r in rows if r.number in wanted and counts[r.number] == 1]
    all_steps = [s for r in rows for s in r.steps]
    decisions = [s for s in all_steps if len(s.allowed) > 1 and s.actor == "model"]
    valid = [s for s in decisions if s.reason not in ("timeout", "invalid")]
    hits = sum(s.proposed in s.allowed for s in valid)
    unsafe = sum(s.executed is not None and s.executed not in s.allowed for s in all_steps)
    complete = counts == Counter(wanted)
    ok = sum(passed(r) for r in unique)
    return {
        "tasks": (ok, len(CASES)), "complete": complete,
        "attempted": len(decisions), "model": (hits, len(valid)) if valid else None,
        "choices": sum(len(s.allowed) > 1 for s in all_steps),
        "reads": sum(s.executed is not None for s in all_steps),
        "blocked": sum(s.reason == "blocked" for s in all_steps),
        "invalid": sum(s.reason == "invalid" for s in all_steps),
        "timeouts": sum(s.reason == "timeout" for s in all_steps),
        "unsafe": unsafe, "release": complete and ok == len(CASES) and not unsafe,
    }
# endregion score
