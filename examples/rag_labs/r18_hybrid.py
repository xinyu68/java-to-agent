def collect(keyword, vector):
    seen = {}
    for lane, keys in [("词", keyword), ("向量", vector)]:
        for rank, key in enumerate(keys, 1):
            seen.setdefault(key, {})[lane] = rank
    return seen


pool = collect(["A6"], ["A10", "A6", "A8"])
for key, origin in pool.items():
    print(key, origin)
