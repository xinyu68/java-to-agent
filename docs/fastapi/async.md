# 同步、异步与阻塞

已有一个同步文件读取函数，还要并发等两次外部 API。把整个项目机械地改成 `async def`，很可能让其他请求也一起停住。

## 谁负责把工作交给线程池

| 写法 | FastAPI 默认处理方式 | 适用场景 |
|---|---|---|
| `def` 路由或普通同步依赖 | 在线程池里执行 | 同步数据库驱动、同步 SDK |
| `async def` 路由 | 在事件循环中执行 | 等待异步网络和异步数据库 |
| 在异步路由中直接调用自己的同步函数 | 当前线程直接执行 | 只有短小、确定不阻塞的运算 |

## 在同一个请求里并发查询

<<< @/../examples/web/f11_async.py [web/f11_async.py]

`asyncio.gather` 把两个相互独立的等待重叠起来。旧函数使用同步等待，所以交给 `asyncio.to_thread`。如果两次调用有依赖，例如先查权限再读取受保护的正文，就应该先等授权成功再查正文。

## 调试时检查调用链

1. 在 `legacy_title` 和 `get_tags` 内分别打印 `threading.current_thread().name`，观察线程名。
2. 如果把 `await asyncio.to_thread(legacy_title)` 改为 `legacy_title()`，同步等待会在构造 `gather` 参数期间立即发生，返回的字符串也无法作为协程等待。
3. 在路由内部调用 `asyncio.run` 会遇到“已有事件循环正在运行”。此处由服务器管理循环，直接 `await` 就够了。

给外部服务加超时还要考虑取消。取消等待方不一定能中止线程中已经执行的同步请求，旧客户端本身也要有超时。

## 自己动手

把标签查询改成可选操作。为它设置 10 毫秒的超时，超时后仍返回标题，并标记标签结果不可用。

::: details 展开参考解法与验收结果
```python
async def optional_tags():
    try:
        async with asyncio.timeout(0.01):
            return await get_tags()
    except TimeoutError:
        return None
```

把 `gather` 的第二项改为 `optional_tags()`。响应中 `tags` 为 null，标题仍是“接口规范”。同步修改原断言，避免把不可用和空数组混淆。
:::

延伸阅读 · [FastAPI 并发与异步](https://fastapi.tiangolo.com/zh/async/)
