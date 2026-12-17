runs = [
    {"name": "A", "passed": 9, "leaks": 1, "ms": 300},
    {"name": "B", "passed": 8, "leaks": 0, "ms": 450},
    {"name": "C", "passed": 9, "leaks": 0, "ms": 700},
]
eligible = [r for r in runs if not r["leaks"] and r["passed"] >= 8]
best = min(eligible, key=lambda r: r["ms"], default=None)
print(best["name"] if best else "暂无合格方案")
