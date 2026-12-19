"""全部为假设数据，费用单位为教学点数，和供应商价格无关。"""
from decimal import Decimal


def points(input_tokens, output_tokens, in_price, out_price):
    return (input_tokens * Decimal(in_price) + output_tokens * Decimal(out_price)) / 1000


if __name__ == "__main__":
    for name, count, tokens_in, tokens_out, passed in [
        ("single", 10, 8000, 1000, 9), ("team", 10, 12000, 2000, 10)
    ]:
        total = points(tokens_in, tokens_out, "1", "4")
        unit = round(total / passed, 2) if passed else "无成功请求"
        print(name, f"{passed}/{count}", "总点数", total, "每成功一题", unit)
