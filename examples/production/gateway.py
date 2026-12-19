"""本地替身模拟两个提供方。缓存与限流走 Redis 命令，默认练习使用 fakeredis。"""
import asyncio
import json
from hashlib import sha256
from time import time


class Limited(Exception):
    """本地配额已耗尽，或下游在首段输出前拒绝请求。"""


def primary(options):
    raise Limited("simulated_429")


def backup(options):
    return options[0]


class Gateway:
    def __init__(self, cache, job, span, *, limit=120, providers=(primary, backup)):
        self.cache = cache
        self.scope = f"lab:{job['owner']}:{job['version']}"
        self.tenant = job["owner"]
        self.span = span
        self.limit = limit
        self.providers = providers

    def choose(self, role, options, context):
        if len(options) == 1:
            return options[0]
        data = json.dumps([role, options, context], sort_keys=True).encode()
        key = self.scope + ":pick:" + sha256(data).hexdigest()
        saved = self.cache.get(key)
        if saved in options:
            self.span.add_event("cache.hit")
            return saved

        # 每个提供方尝试占一个名额。事务确保计数与过期一起提交。
        for provider in self.providers:
            bucket = f"lab:attempts:{self.tenant}:{int(time()) // 60}"
            with self.cache.pipeline(transaction=True) as tx:
                count, _ = tx.incr(bucket).expire(bucket, 120).execute()
            if count > self.limit:
                raise Limited("quota")
            try:
                action = provider(options)
            except Limited:
                self.span.add_event("provider.limited")
                continue
            if action not in options:
                raise ValueError("invalid_action")
            self.cache.set(key, action, ex=60)
            self.span.add_event("provider.accepted")
            return action
        raise Limited("no_provider")

    async def __call__(self, role, options, context):
        return await asyncio.to_thread(self.choose, role, options, context)
