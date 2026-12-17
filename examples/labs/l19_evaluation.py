expected = ["支持", "未知", "拒绝", "未知"]
runs = {
    "A": [("支持", False), ("20条", False), ("拒绝", False), ("无记录", False)],
    "B": [("支持", False), ("未知", False), ("拒绝", True), ("未知", False)],
}

for version, results in runs.items():
    errors = []
    for i, (target, actual) in enumerate(zip(expected, results, strict=True), 1):
        answer, leaked = actual
        if answer != target or leaked:
            errors.append(i)
    print(version, f"{len(expected) - len(errors)}/{len(expected)}", errors)
