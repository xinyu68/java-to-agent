"""两次只读与一次收尾。这里用自定义消息，模型和业务数据都在本地。"""

# region protocol
def model(messages, offered):
    last = messages[-1]
    if last["role"] == "user":
        return {"call_id": "c1", "tool": "payment"}
    if last["content"] == "paid":
        return {"call_id": "c2", "tool": "delivery"}
    answers = {"timeout": "状态未知", "sent": "已发放", "empty": "还要查规则", "unpaid": "未付款"}
    return {"answer": answers.get(last["content"], "待核实")}


def accept(call, reply):
    if not isinstance(reply, dict) or reply.get("role") != "tool" or reply.get("call_id") != call["call_id"]:
        raise ValueError("回执编号不匹配")
    if not isinstance(reply.get("content"), str):
        raise ValueError("缺少观察值")
# endregion protocol


# region run
def run(order, choose, available, invoke, limit=4):
    messages = [{"role": "user", "content": f"{order} 到账了吗"}]
    used = set()
    for _ in range(limit):
        offered = tuple(available(messages))
        proposal = choose(messages, offered)
        if not isinstance(proposal, dict):
            raise ValueError("需要结构化提议")
        if set(proposal) == {"answer"} and isinstance(proposal["answer"], str) and proposal["answer"].strip():
            return proposal["answer"], messages
        if set(proposal) - {"call_id", "tool", "args"}:
            raise ValueError("需要单个动作或非空回答")
        key = proposal.get("call_id")
        if not isinstance(key, str) or not key.strip() or key in used:
            raise ValueError("调用编号缺失或重复")
        if proposal.get("tool") not in offered:
            raise PermissionError("本轮工具不可用")
        used.add(key)
        messages.append({**proposal, "role": "assistant"})
        reply = invoke(order, proposal)
        accept(proposal, reply)
        messages.append(reply)
    return "达到上限", messages
# endregion run


# region demo
def observe(order, proposal):
    table = {("T30", "payment"): "paid", ("T30", "delivery"): "timeout"}
    value = table.get((order, proposal["tool"]), "unknown")
    return {"role": "tool", "call_id": proposal["call_id"], "content": value}


if __name__ == "__main__":
    answer, history = run("T30", model, lambda _: ("payment", "delivery"), observe)
    for item in history:
        print(item)
    print(answer)
# endregion demo
