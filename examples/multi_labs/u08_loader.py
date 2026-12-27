"""只处理随课程发布的受信任目录，正文作为文本交给读者。"""
from pathlib import Path

import yaml

ROOT = Path(__file__).with_name("skills")
# 注册表由宿主维护，模型不能指定文件路径或扩展允许的动作。
KEYWORDS = {
    "order-query": ("订单",),
    "payment-check": ("支付", "扣款"),
    "refund-analysis": ("退款",),
    "report-generator": ("报告",),
}
# 本次只开放三项能力，返回教学数据或草稿。
ACTIONS = {
    "order-query": lambda: "A17 ordinary",
    "payment-check": lambda: "A17 paid",
    "report-generator": lambda: "A17 待补齐证据的报告草稿",
}


def read_skill(name: str, *, body=False):
    if name not in KEYWORDS:
        raise ValueError("unregistered")
    path = ROOT / name / "SKILL.md"
    with path.open(encoding="utf-8") as stream:
        if stream.readline().strip() != "---":
            raise ValueError("missing_header")
        header = []
        for line in stream:
            if line.strip() == "---":
                break
            header.append(line)
        else:
            raise ValueError("missing_end")
        meta = yaml.safe_load("".join(header))
        if not isinstance(meta, dict) or meta.get("name") != name:
            raise ValueError("invalid_name")
        text = meta.get("description")
        if not isinstance(text, str) or not text.strip() or len(text) > 1024:
            raise ValueError("invalid_description")
        return text if not body else stream.read().strip()


# region select
def handle(question: str, catalog: dict, *, activate=None, actions=ACTIONS):
    hits = [name for name in catalog
            if name in KEYWORDS and any(word in question for word in KEYWORDS[name])]
    if len(hits) != 1:
        return "请明确一个任务"
    name = hits[0]
    if name not in ACTIONS or name not in actions:
        return f"{name} 无权执行"
    # 固定教材读取随包文件。支持换版的入口由宿主注入，只使用一次核对过的文本。
    instructions = read_skill(name, body=True) if activate is None else activate(name)
    if instructions in ("changed", "mismatch", "denied"):
        return instructions
    if not isinstance(instructions, str) or not instructions.strip():
        raise ValueError("empty_skill")
    return f"{name} | {instructions} | {actions[name]()}"
# endregion select


if __name__ == "__main__":
    catalog = {name: read_skill(name) for name in KEYWORDS}
    print(list(catalog))
    for question in ("核对支付", "退款", "你好", "查询订单并检查支付"):
        print(handle(question, catalog))
