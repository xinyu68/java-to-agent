"""串行样本，每条模型记录代表一次实际发送尝试。价格为教学假设。"""
from decimal import Decimal

events = [
    {"request": "r1", "step": "model", "attempt": 1, "ms": 210, "input": 300, "output": 40},
    {"request": "r1", "step": "tool", "ms": 35},
    {"request": "r1", "step": "model", "attempt": 2, "ms": 180, "input": 430, "output": 60},
]


def summarize(records, request):
    known = Decimal(0)
    missing, seen = [], set()
    ms = 0
    for row in records:
        if row["request"] != request:
            continue
        ms += row["ms"]
        if row["step"] != "model":
            continue
        attempt = row["attempt"]
        if attempt in seen:
            raise ValueError("尝试编号重复")
        seen.add(attempt)
        tokens = row.get("input"), row.get("output")
        if not all(type(n) is int and n >= 0 for n in tokens):
            missing.append(attempt)
            continue
        inp, out = tokens
        known += (inp * Decimal("2") + out * Decimal("8")) / 1_000_000
    if not seen:
        raise ValueError("没有该请求的模型记录")
    return {"ms": ms, "known": known, "missing": missing, "total": None if missing else known}


def can_reserve(bill, extra=Decimal("0.001"), limit=Decimal("0.003")):
    return bill["total"] is not None and bill["total"] + extra <= limit


if __name__ == "__main__":
    incomplete = [*events[:2], {"request": "r1", "step": "model", "attempt": 2, "ms": 180}]
    for records in (events, incomplete):
        bill = summarize(records, "r1")
        total = "未知" if bill["total"] is None else bill["total"]
        print(bill["ms"], "已知", bill["known"], "缺失", bill["missing"],
              "总费用", total, "能否再预留 0.001", can_reserve(bill))
