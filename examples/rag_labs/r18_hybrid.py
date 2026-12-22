# region collect
def collect(keyword, vector):
    seen = {}
    for lane, keys in [("词", keyword), ("向量", vector)]:
        for rank, key in enumerate(keys, 1):
            seen.setdefault(key, {})[lane] = rank
    return seen


if __name__ == "__main__":
    pool = collect(["A6"], ["A10", "A6", "A8"])
    for key, origin in pool.items():
        print(key, origin)
# endregion collect


# region fallback
def run(keyword, vector, allow_degraded):
    results = {}
    failures = []
    for name, search in (("词", keyword), ("向量", vector)):
        try:
            results[name] = list(search())
        except TimeoutError:
            failures.append(name)
    pool = collect(results.get("词", []), results.get("向量", []))
    if failures:
        if not allow_degraded or not pool:
            return "failed", {}, failures
        return "degraded", pool, failures
    return "ok" if pool else "empty", pool, []
# endregion fallback
