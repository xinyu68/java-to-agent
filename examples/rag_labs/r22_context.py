def pack(candidates, budget):
    selected = []
    for key, cost in candidates:
        if key in selected or cost > budget:
            continue
        selected.append(key)
        budget -= cost
    return selected, budget


ranked = [("A1", 70), ("A1", 70), ("A2", 50), ("A9", 25)]
print(pack(ranked, 100))
print(pack(ranked, 120))
