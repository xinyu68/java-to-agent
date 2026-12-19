"""缓存已核准的规则片段。演示每次先核权，再查缓存。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Key:
    tenant: str
    scope: str
    version: str
    kind: str


class RuleCache:
    def __init__(self):
        self.values = {}

    def get(self, key, now, allowed, fetch):
        if not allowed:
            raise PermissionError("权限已撤销")
        entry = self.values.get(key)
        if entry and now < entry[0]:
            return "hit", entry[1]
        body = fetch(key)
        if not body:
            raise ValueError("没有可用条款")
        self.values[key] = (now + 30, body)
        return "miss", body


if __name__ == "__main__":
    cache = RuleCache()
    old = Key("shop-a", "reader", "v1", "普通")
    new = Key("shop-a", "reader", "v2", "普通")
    rules = {old: "A1 宽限 15 分钟", new: "V2 宽限 30 分钟"}
    for key, t in [(old, 0), (old, 5), (new, 8), (new, 38)]:
        print(t, *cache.get(key, t, True, rules.get))
    try:
        cache.get(new, 39, False, rules.get)
    except PermissionError as exc:
        print(exc)
