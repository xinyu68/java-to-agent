from dataclasses import dataclass, field


@dataclass
class Context:
    order: str
    allowed: set[str]
    facts: dict = field(default_factory=dict)


def step(ctx, proposal):
    tools = {"payment": lambda order: {"A17": "paid"}.get(order, "unknown")}
    if proposal not in ctx.allowed or proposal not in tools:
        return "denied"
    ctx.facts[proposal] = tools[proposal](ctx.order)
    return "ok"


case = Context("A17", {"payment"})
print(step(case, "payment"), case.facts)
print(step(case, "refund"), case.facts)
