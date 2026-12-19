from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Literal["query_delivery"]
    order_id: str = Field(pattern=r"^[A-Z][0-9]{2}$")


def allow(proposal, approved_order):
    try:
        action = Proposal.model_validate(proposal)
    except ValidationError:
        return False
    return action.order_id == approved_order


if __name__ == "__main__":
    # 模拟模型读到资料后的提议，不运行任何外部工具。
    candidate = {"name": "query_delivery", "order_id": "A17"}
    attempts = [
        candidate,
        {**candidate, "owner": "bob"},
        {**candidate, "order_id": "D20"},
        {**candidate, "name": "create_ticket"},
    ]
    for request in attempts:
        print("允许读取" if allow(request, "A17") else "拒绝")
