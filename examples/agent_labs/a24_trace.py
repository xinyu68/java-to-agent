from decimal import Decimal

# 固定的模拟用量，延迟单位毫秒。价格为教学假设。
events = [
    {"step": "model", "ms": 210, "input": 300, "output": 40},
    {"step": "tool", "ms": 35},
    {"step": "model", "ms": 180, "input": 430, "output": 60},
]
used_in = sum(row.get("input", 0) for row in events)
used_out = sum(row.get("output", 0) for row in events)
cost = (used_in * Decimal("2") + used_out * Decimal("8")) / 1_000_000
print("串行毫秒", sum(row["ms"] for row in events))
print(used_in, used_out, "模拟费用", cost)
print("能否再预留 0.001", cost + Decimal("0.001") <= Decimal("0.003"))
