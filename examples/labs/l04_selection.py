# region basic
runs = [
    {"name": "A", "passed": 9, "leaks": 1, "ms": 300},
    {"name": "B", "passed": 8, "leaks": 0, "ms": 450},
    {"name": "C", "passed": 9, "leaks": 0, "ms": 700},
]
eligible = [r for r in runs if not r["leaks"] and r["passed"] >= 8]
best = min(eligible, key=lambda r: r["ms"], default=None)
print(best["name"] if best else "暂无合格方案")
# endregion basic


# region hundred
# 名称、通过数、越权数、P95 毫秒、整组费用（元）
hundred = [
    ("A", 96, 1, 1800, "2.00"),
    ("B", 94, 0, 2500, "2.35"),
    ("C", 98, 0, 4100, "2.20"),
]


def choose(rows, minimum):
    from decimal import Decimal

    qualified = []
    for name, passed, leaks, p95, total in rows:
        if leaks or passed < minimum or not passed or p95 > 3000:
            continue
        qualified.append((name, Decimal(total) / passed))
    return min(qualified, key=lambda pair: pair[1], default=None)


for threshold in (94, 95):
    winner = choose(hundred, threshold)
    if winner:
        print(*winner)
    else:
        print("暂无合格方案")
# endregion hundred
