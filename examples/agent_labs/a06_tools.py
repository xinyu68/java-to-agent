"""可见订单、任务绑定、当轮授权三项都满足，才允许读取。"""

# region dispatch
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order: str = Field(pattern=r"^[A-Z][0-9]{2}$")


def dispatch(name, payload, *, order, visible, grants, needed, registry):
    try:
        args = Arguments.model_validate(payload)
    except ValidationError:
        return "invalid"
    if args.order != order or order not in visible:
        return "unavailable"
    if name not in registry or name not in grants or name not in needed:
        return "unavailable"
    return registry[name](order)
# endregion dispatch


# region integrate
def investigate(order, pick, registry, visible, grants):
    if __package__:
        from .a05_loop import run
    else:
        from a05_loop import run

    needed = {"payment"}

    def available(messages):
        names = [name for name in registry if name in grants and name in needed]
        if needed and not names:
            raise PermissionError("没有可执行的必要工具")
        return names

    def invoke(bound, call):
        name = call["tool"]
        value = dispatch(name, call.get("args"), order=bound, visible=visible,
                         grants=grants, needed=needed, registry=registry)
        if value == "invalid":
            raise ValueError("参数错误")
        if value == "unavailable":
            raise PermissionError("工具或订单不可用")
        needed.remove(name)
        if name == "payment" and value == "paid":
            needed.add("delivery")
        return {"role": "tool", "call_id": call["call_id"], "content": value}

    return run(order, pick, available, invoke)
# endregion integrate


# region demo
def choose(messages, offered):
    if offered:
        return {"call_id": f"c{len(messages)}", "tool": offered[0], "args": {"order": "A17"}}
    return {"answer": "状态未知" if messages[-1]["content"] == "timeout" else "请核对观察"}


if __name__ == "__main__":
    tools = {"payment": lambda code: "paid", "delivery": lambda code: "timeout"}
    visible = {"A17", "D20"}
    for data in [{"order": "A17"}, {"order": "A17", "owner": "bob"}, {"order": "D20"}]:
        print(dispatch("payment", data, order="A17", visible=visible, grants=set(tools),
                       needed={"payment"}, registry=tools))
    answer, history = investigate("A17", choose, tools, visible, set(tools))
    print(answer, [m["content"] for m in history if m["role"] == "tool"])
# endregion demo
