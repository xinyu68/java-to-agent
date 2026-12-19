"""只演示谁接收下一轮消息。授权状态由服务端提供。"""
from dataclasses import dataclass, replace

NEXT = {"support": {"trade"}, "trade": {"policy"}, "policy": set()}
VISIBLE = {"P40": "预售", "A17": "普通"}


@dataclass(frozen=True)
class Session:
    order: str
    active: str = "support"
    revision: int = 0
    evidence: tuple[str, ...] = ()


def transfer(state, target, expected_revision):
    if state.revision != expected_revision:
        raise ValueError("stale")
    if target not in NEXT[state.active]:
        raise ValueError("invalid_transition")
    if state.order not in VISIBLE:
        raise PermissionError("not_found")
    if target == "policy" and state.evidence != ("paid", "empty"):
        raise ValueError("missing_evidence")
    return replace(state, active=target, revision=state.revision + 1)


def reply(state):
    if state.order not in VISIBLE:
        raise PermissionError("not_found")
    if state.active == "policy":
        return {"普通": "核对 A1 宽限期", "预售": "按 A2 核对约定发货日"}[VISIBLE[state.order]]
    return "继续核实"


if __name__ == "__main__":
    session = transfer(Session("P40"), "trade", 0)
    print(session.active, session.revision)
    # 模拟服务端已经核验的读取结果。
    session = replace(session, evidence=("paid", "empty"))
    session = transfer(session, "policy", 1)
    print(session.active, session.revision, reply(session))
    for target, revision in [("policy", 1), ("trade", 2)]:
        try:
            transfer(session, target, revision)
        except ValueError as error:
            print(error)
