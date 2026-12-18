def model(messages):
    # 脚本替身只读观察值，返回动作或最终文本。
    last = messages[-1]
    if last["role"] == "user":
        return {"call_id": "c1", "tool": "payment"}
    if last["content"] == "paid":
        return {"call_id": "c2", "tool": "delivery"}
    return {"answer": "状态未知" if last["content"] == "timeout" else "请复核"}


def run(tools):
    messages = [{"role": "user", "content": "A17 到账了吗"}]
    for _ in range(4):
        proposal = model(messages)
        if "answer" in proposal:
            return proposal["answer"]
        messages.append({"role": "assistant", **proposal})
        name = proposal["tool"]
        if name not in tools:
            return "未知工具"
        value = tools[name]("A17")
        result = {"role": "tool", "call_id": proposal["call_id"], "content": value}
        print(result)
        messages.append(result)
    return "达到上限"


print(run({"payment": lambda order: "paid", "delivery": lambda order: "timeout"}))
