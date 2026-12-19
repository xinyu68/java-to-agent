"""模拟路由登记，只用标准库观察异步包装与装饰器位置。"""

import asyncio
from functools import wraps

routes = {}


def get(path):
    def register(func):
        routes[path] = func
        return func

    return register


def audit(label):
    def decorate(func):
        @wraps(func)
        async def wrapped(*args, **kwargs):
            print("进入", label)
            try:
                return await func(*args, **kwargs)
            finally:
                print("退出", label)

        return wrapped

    return decorate


@get("/docs")
@audit("外层")
@audit("内层")
async def docs(limit: int):
    await asyncio.sleep(0)
    return limit


@audit("漏记")
@get("/draft")
async def draft(limit: int):
    return limit


async def main():
    print(routes["/docs"] is docs, routes["/draft"] is draft)
    print(await routes["/docs"](limit=3))
    print(await routes["/draft"](limit=1))


if __name__ == "__main__":
    asyncio.run(main())
