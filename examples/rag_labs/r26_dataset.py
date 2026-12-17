cases = [
    ({"A1"}, ["A1", "A5"]),
    ({"A1", "A2"}, ["A1", "A7"]),
    (set(), ["A8"]),
]
for gold, found in cases:
    if not gold:
        print("单独检查拒答")
    elif gold.issubset(found):
        print("证据齐全")
    else:
        print("缺少", sorted(gold.difference(found)))
