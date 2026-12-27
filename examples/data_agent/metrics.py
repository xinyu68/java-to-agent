"""保存分子、分母和样本信息，最后一步才格式化百分数。"""

from fractions import Fraction


def totals(rows):
    return sum(row[1] for row in rows), sum(row[2] for row in rows)


def rate(rows):
    paid, refunded = totals(rows)
    return Fraction(refunded, paid) if paid else None


# region contribution
def contribution(old, new):
    old_n, _ = totals(old)
    new_n, _ = totals(new)
    if not old_n or not new_n:
        return None
    left = {region: done for region, _, done in old}
    right = {region: done for region, _, done in new}
    return {area: Fraction(right.get(area, 0), new_n) - Fraction(left.get(area, 0), old_n)
            for area in sorted(left.keys() | right.keys())}
# endregion contribution


def describe(rows):
    paid, done = totals(rows)
    share = rate(rows)
    return "无支付，比例不可计算" if share is None else f"{done}/{paid} = {float(share):.1%}"


def compare(old, new):
    parts = contribution(old, new)
    if parts is None:
        return "缺少可比的支付样本"
    change = rate(new) - rate(old)
    assert sum(parts.values()) == change
    text = "，".join(f"{k}区 {float(v * 100):+.1f}" for k, v in parts.items())
    return f"变化 {float(change * 100):+.1f} 个百分点，贡献按百分点计为 {text}。原因待核实。"
