import json


def guard(proposals, limit, deadline, clock):
    seen = set()
    for name, args in proposals:
        if clock() >= deadline:
            return "deadline"
        key = (name, json.dumps(args, sort_keys=True))
        if key in seen:
            return "duplicate"
        if len(seen) >= limit:
            return "budget"
        seen.add(key)
    return "done"


first = ("search", {"q": "A17", "k": 1})
again = ("search", {"k": 1, "q": "A17"})
print(guard([first, again], 2, 20, lambda: 10))
print(guard([first], 0, 20, lambda: 10))
print(guard([first], 2, 20, lambda: 20))
