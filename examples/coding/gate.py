"""教学 CI 判定器。只读结构化检查结果，不读取仓库或启动命令。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Check:
    name: str
    revision: str
    outcome: str


def evaluate(revision: str, evidence: list[Check]):
    required = {"python", "java", "contract"}
    if not revision:
        raise ValueError("需要正在审查的版本")
    seen = {}
    for item in evidence:
        if item.revision != revision or item.name not in required:
            continue
        if item.name in seen:
            raise ValueError("同一版本存在多次结果，请先确定有效运行批次")
        seen[item.name] = item.outcome
    failed = [name for name in sorted(required) if seen.get(name) != "success"]
    return ("HOLD" if failed else "REVIEW_REQUIRED"), failed


if __name__ == "__main__":
    records = [Check("python", "v2", "success"), Check("java", "v2", "success"),
               Check("contract", "v1", "success")]
    print(evaluate("v2", records))
    records.append(Check("contract", "v2", "success"))
    print(evaluate("v2", records))
