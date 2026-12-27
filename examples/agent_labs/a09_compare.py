"""对照自动循环和手写循环。只使用当前教学脚本，复杂输入见 a09_verified。"""

from agent_labs.a01_clarify import target
from agent_labs.a09_langchain import automatic, manual


# region compare
def inspect(visible, selected, run):
    order, reply = target(visible, selected)
    if order is None:
        return reply, 0
    human, request, receipt, final = run(order)
    call, = request.tool_calls
    if receipt.tool_call_id != call["id"] or call["args"] != {"order": order}:
        raise ValueError("回执与当前请求不符")
    if receipt.content == "paid" and final.content == "已扣款":
        return final.content, 1
    return "无法确认付款", 1


if __name__ == "__main__":
    for choice in [None, "A17", "B01"]:
        for run in [manual, automatic]:
            print(run.__name__, inspect(["A17", "B01"], choice, run))
# endregion compare
