from fakeredis import FakeRedis

cache = FakeRedis(decode_responses=True)
records = {("alice", 7): "第一版"}


def cache_key(owner: str, doc_id: int) -> str:
    return f"docs:v1:{owner}:{doc_id}"


def read_title(owner: str, doc_id: int) -> str:
    key = cache_key(owner, doc_id)
    cached = cache.get(key)
    if cached is not None:
        return cached
    print("回源", key)
    title = records[owner, doc_id]
    cache.set(key, title, ex=60)
    return title


print(read_title("alice", 7))
print(read_title("alice", 7))
records["alice", 7] = "第二版"
cache.delete(cache_key("alice", 7))
print(read_title("alice", 7))
