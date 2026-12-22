# region basic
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
# endregion basic


# region recheck
# 一轮的三条记录必须一起保留或一起移除
old = {
    "revision": 1, "cost": 40,
    "items": ["问每页上限", "read(7) / c7", "回填 c7 每页 500 条"],
}


def prepare(visible, documents, room):
    from math import ceil

    if 7 not in visible:
        return [], None
    revision, limit = documents[7]
    keep = old["revision"] == revision and old["cost"] <= room
    history = old["items"] if keep else []
    return [*history, f"现行上限 {limit} 条", "1000 条最少几次？"], ceil(1000 / limit)


documents = {7: (2, 80)}
print(prepare({7}, documents, room=50))
print(prepare(set(), documents, room=50))
# endregion recheck
