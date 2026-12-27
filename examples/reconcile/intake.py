"""处理已经由表单确认的目标。没有自由文本识别，也没有复核提交入口。"""

from dataclasses import dataclass

from . import agent


# region decide
@dataclass(frozen=True)
class Selection:
    order: str = ""
    task: str = ""
    evidence: tuple[str, ...] = ()


def inspect(db, previous, *, orders=(), same=False, question="", at="10:05"):
    # 只有明确选择“沿用这笔”，才允许回看。新选择与该按钮互斥。
    if same and not orders and previous.order:
        orders = (previous.order,)
    elif same or len(orders) != 1 or not orders[0].strip():
        return Selection(), {"status": "clarify", "tools": [], "evidence": []}

    result = agent.ask(db, order=orders[0].strip(), at=at, question=question)
    if result["status"] == "not_found":
        return Selection(), result
    return Selection(result["order"], result["task_id"], tuple(result["evidence"])), result
# endregion decide
