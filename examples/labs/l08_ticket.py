"""先核对票面，再和订单上的票号比较。"""
from pydantic import BaseModel, ConfigDict


class Ticket(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    ticket: str | None
    count: int | None
    cents: int | None


def review(row):
    if row.ticket is None or row.count is None or row.cents is None:
        return "缺字段，复核"
    if len(row.ticket) != 3 or not row.ticket.isascii() or not row.ticket.isdigit():
        return "票号异常，复核"
    if row.count <= 0 or row.cents != row.count * 600:
        return "金额异常，复核"
    return "通过本地规则"


def review_for_order(row, expected_ticket):
    result = review(row)
    if result != "通过本地规则":
        return result
    if row.ticket != expected_ticket:
        return "票号不匹配，复核"
    return result


if __name__ == "__main__":
    for amount in (1800, 1600, None):
        row = Ticket(ticket="072", count=3, cents=amount)
        print(row.cents, review(row))
    other = Ticket(ticket="073", count=3, cents=1800)
    print(other.ticket, review_for_order(other, "072"))
