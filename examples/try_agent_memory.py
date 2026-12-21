"""偏好的使用范围和删除。单进程模拟，版本号由上游事件携带。"""
from langgraph.store.memory import InMemoryStore


# region remember
def remember(store, scope, revision, language, *, confirmed):
    if not confirmed:
        return "ignored"
    old = store.get(scope, "language")
    if old and revision <= old.value["revision"]:
        return "stale"
    if language not in ("中文", "英文", None):
        raise ValueError("不接受自由文本指令")
    entry = {"revision": revision}
    if language is not None:
        entry["language"] = language
    store.put(scope, "language", entry)
    return "forgotten" if language is None else "saved"
# endregion remember


def preference(store, scope):
    item = store.get(scope, "language")
    return item.value.get("language") if item else None


def demo():
    store = InMemoryStore()
    alice = ("shop-a", "alice", "preferences")
    other = ("shop-b", "alice", "preferences")
    for rev, value, confirmed in [
        (1, "英文", False), (2, "中文", True), (3, None, True), (2, "中文", True)
    ]:
        result = remember(store, alice, rev, value, confirmed=confirmed)
        print(result, preference(store, alice), preference(store, other))


if __name__ == "__main__":
    demo()
