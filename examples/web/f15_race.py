"""按固定次序交错两个请求，不需要 Redis 服务。"""

import json

from fakeredis import FakeRedis
from redis.exceptions import WatchError


# region race
def run(protect):
    cache = FakeRedis(decode_responses=True)
    key = "docs:v1:alice:7"
    revision = f"{key}:rev"
    db = {"title": "第一版"}
    with cache.pipeline() as pipe:
        if protect:
            pipe.watch(revision)
        assert cache.get(key) is None
        old = json.dumps(db, ensure_ascii=False)  # A 读完，尚未回填

        db["title"] = "第二版"  # B 已提交
        with cache.pipeline(transaction=True) as writer:
            writer.incr(revision).delete(key).execute()

        try:
            pipe.multi()
            pipe.set(key, old, ex=60)
            pipe.execute()
        except WatchError:
            print("revision changed")
    cached = cache.get(key)
    if cached is None:
        cached = json.dumps(db, ensure_ascii=False)
        cache.set(key, cached, ex=60)
    assert 0 < cache.ttl(key) <= 60
    return json.loads(cached)["title"]


# endregion race


def verify():
    assert run(False) == "第一版"
    assert run(True) == "第二版"
    print("第一版 -> 第二版")


if __name__ == "__main__":
    verify()
