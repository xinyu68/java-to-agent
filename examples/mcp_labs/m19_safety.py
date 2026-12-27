from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Literal["query_delivery"]
    order_id: str = Field(pattern=r"^[A-Z][0-9]{2}$")


@dataclass(frozen=True)
class Approval:
    order: str
    provider: str
    revision: int


def invoke(proposal, approval, routes):
    try:
        action = Proposal.model_validate(proposal)
    except ValidationError:
        return "拒绝"
    if action.order_id != approval.order or action.name not in routes:
        return "拒绝"
    # 名称、提供方、修订和处理器来自同一个已审核的路由快照。
    provider, revision, read = routes[action.name]
    if (provider, revision) != (approval.provider, approval.revision):
        return "需重新确认"
    return read(action.order_id)


if __name__ == "__main__":
    # 模拟模型读到资料后的提议，不运行任何外部工具。
    candidate = {"name": "query_delivery", "order_id": "A17"}
    attempts = [
        candidate,
        {**candidate, "owner": "bob"},
        {**candidate, "order_id": "D20"},
        {**candidate, "name": "create_ticket"},
    ]
    approved = Approval("A17", "delivery-a", 1)
    calls = []

    def read(order):
        calls.append(order)
        return "允许读取"

    for request in attempts:
        print(invoke(request, approved, {"query_delivery": ("delivery-a", 1, read)}))
    calls.clear()
    for route in (("delivery-b", 1, read), ("delivery-a", 2, read)):
        print(invoke(candidate, approved, {"query_delivery": route}), "读取", len(calls))
