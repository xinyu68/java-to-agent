"""比较两种执行策略。用脚本选动作，省去模型调用。"""
DELIVERY = {"A17": "empty", "T30": "timeout"}


def act(tool: str, order: str) -> str:
    if tool == "delivery":
        return DELIVERY[order]
    if tool == "rule":
        return "A1"
    raise ValueError(tool)


def next_tool(facts: dict) -> str | None:
    if "delivery" not in facts:
        return "delivery"
    if facts["delivery"] == "empty" and "rule" not in facts:
        return "rule"
    return None


def run(order: str, strategy: str) -> dict:
    facts = {}
    if strategy == "react":
        while (tool := next_tool(facts)) is not None:
            facts[tool] = act(tool, order)
    elif strategy == "plan":
        plan = ("delivery", "rule")
        for tool in plan:
            facts[tool] = act(tool, order)
    else:
        raise ValueError(strategy)
    return facts


if __name__ == "__main__":
    for order in DELIVERY:
        for strategy in ("react", "plan"):
            print(order, strategy, run(order, strategy))
