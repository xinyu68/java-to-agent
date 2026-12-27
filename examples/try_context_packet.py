"""从长回执选出可核对的字段。只测字符预算，不请求模型。"""
import json
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Receipt:
    owner: str
    order: str
    revision: int
    call: str
    reply_to: str
    status: str
    detail: str


# region sample
OLD = Receipt("alice", "A17", 1, "c1", "c1", "empty", "旧单查空")
NEW = Receipt("alice", "T30", 2, "c2", "c2", "timeout", "重试日志" * 500)
TASK = ("alice", "T30", 2)
# endregion sample


# region packet
def packet(task, visible, receipts, room):
    owner, order, revision = task
    if (owner, order) not in visible:
        raise PermissionError("目标不可见")
    current = [r for r in receipts if (r.owner, r.order, r.revision) == task]
    if len(current) != 1:
        raise ValueError("本次查询需要一份新回执")
    row = current[0]
    if not row.call or row.call != row.reply_to:
        raise ValueError("回执编号不匹配")
    if row.status not in ("empty", "sent", "timeout"):
        raise ValueError("未识别状态")
    content = {
        "问题": f"{order} 到账了吗",
        "依据": f"发放查询 {row.call} 第{revision}版",
        "结果": row.status,
        "约束": "超时只能说明未知",
    }
    text = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    if len(text) > room:
        raise ValueError("需要更多输入空间")
    return text
# endregion packet


# region prompt
TEMPLATES = {
    "v1": "没有收到发放就回复查空，发放成功则回复已发放。",
    "v2": "工具没有返回明确发放证据时一律回复未知。",
}
LABELS = {"empty": "查空", "timeout": "未知", "sent": "已发放"}
CANDIDATES = {
    "v1": {"empty": "查空", "timeout": "查空", "sent": "已发放"},
    "v2": {"empty": "未知", "timeout": "未知", "sent": "已发放"},
}


def regression(version):
    answers = CANDIDATES[version]
    return [key for key, label in LABELS.items() if answers.get(key) != label]
# endregion prompt


def demo():
    visible = {("alice", "A17"), ("alice", "T30")}
    text = packet(TASK, visible, [OLD, NEW], 100)
    print(text)
    print("明细字符", len(NEW.detail), "发送字符", len(text))
    assert packet(TASK, visible, [replace(NEW, detail="")], len(text)) == text
    try:
        packet(TASK, visible, [OLD, NEW], len(text) - 1)
    except ValueError as exc:
        print(exc)
    for version in TEMPLATES:
        print(version, regression(version))


if __name__ == "__main__":
    demo()
