from langgraph.store.memory import InMemoryStore

store = InMemoryStore()
alice = ("shop-a", "alice", "preferences")
bob = ("shop-a", "bob", "preferences")
store.put(alice, "language", {"value": "中文", "source": "用户确认"})
print(store.get(alice, "language").value)
print(store.get(bob, "language"))
store.put(alice, "language", {"value": "英文", "source": "用户修改"})
print(store.get(alice, "language").value["value"])
store.delete(alice, "language")
print(store.get(alice, "language"))
