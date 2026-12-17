def recent(turns, room):
    selected = []
    for label, cost in reversed(turns):
        if cost > room:
            break
        selected.append(label)
        room -= cost
    return list(reversed(selected))


history = [("旧版说明", 70), ("分页规则", 45), ("默认值追问", 25)]
for budget in [80, 60, 20]:
    print(recent(history, budget))
