"""模拟撤回后，旧缓存和摘要尚未来得及刷新。"""
from dataclasses import dataclass

from langgraph.store.memory import InMemoryStore

from try_agent_memory import remember


@dataclass(frozen=True)
class Hint:
    scope: tuple[str, ...]
    revision: int
    language: str


# region assemble
def messages(store, scope, question, hints):
    current = store.get(scope, "language")
    result = []
    if current and "language" in current.value:
        revision = current.value["revision"]
        language = current.value["language"]
        expected = Hint(scope, revision, language)
        if expected in hints:
            result.append({"role": "system", "content": f"回复语言为{language}"})
    result.append({"role": "user", "content": question})
    return result
# endregion assemble


def demo():
    store = InMemoryStore()
    a = ("shop-a", "alice", "preferences")
    b = ("shop-b", "alice", "preferences")
    remember(store, a, 2, "英文", confirmed=True)
    remember(store, b, 2, "中文", confirmed=True)
    cached = Hint(a, 2, "英文")
    summary = Hint(a, 2, "英文")
    old = [cached, summary, Hint(b, 2, "中文")]
    print(messages(store, a, "进度呢", old))
    remember(store, a, 3, None, confirmed=True)
    print(remember(store, a, 2, "英文", confirmed=True))
    print(messages(store, a, "重新查", old))
    print(messages(store, b, "重新查", old))


if __name__ == "__main__":
    demo()
