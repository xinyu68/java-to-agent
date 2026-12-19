# 同步、异步与阻塞

一个摘要接口需要标题和标签。旧 SDK 用同步调用取标题，标签服务提供异步接口。两次查询互相独立，如果在事件循环里直接调用旧 SDK，其他任务也得跟着等。

## 谁负责把工作交给线程池

| 写法 | FastAPI 默认处理方式 | 适用场景 |
|---|---|---|
| `def` 路由或普通同步依赖 | 在线程池里执行 | 同步数据库驱动、同步 SDK |
| `async def` 路由 | 在事件循环中执行 | 等待异步网络和异步数据库 |
| 在异步路由中直接调用自己的同步函数 | 当前线程直接执行 | 只有短小、确定不阻塞的运算 |

## 在同一个请求里并发查询

<<< @/../examples/web/f11_async.py [web/f11_async.py]

```text
{'title': '接口规范', 'tags': ['HTTP']}
```

假设忽略调度开销，从 `GET /summary` 进入路由开始计时。工作线程为标题等待约 20 毫秒，事件循环同时启动标签查询。标签协程等待时会交还控制权，循环还可以接别的任务。两项都成功后，`gather` 按参数顺序把结果交给 `title, tags`，两次等待理想情况下只占约 20 毫秒。

`asyncio.gather` 把两个相互独立的等待重叠起来。旧函数使用同步等待，所以交给 `asyncio.to_thread`。如果两次调用有依赖，例如先查权限再读取受保护的正文，就应该先等授权成功再查正文。

## 调试时检查调用链

1. 在 `legacy_title` 和 `get_tags` 内分别打印 `threading.current_thread().name`（需要先 `import threading`），观察线程名。
2. 如果把 `gather` 里的 `asyncio.to_thread(legacy_title)` 改为 `legacy_title()`，同步等待会在构造 `gather` 参数期间立即发生，返回的字符串也无法作为协程等待。
3. 在路由内部调用 `asyncio.run` 会遇到“已有事件循环正在运行”。此处由服务器管理循环，直接 `await` 就够了。

给外部服务加超时还要考虑取消。取消等待方不一定能中止线程中已经执行的同步请求，旧客户端本身也要有超时。

::: details 自测 · 写成 asyncio.to_thread(legacy_title())，旧函数在哪里执行？
Python 先求实参的值，旧函数会在事件循环线程里同步执行。接着 `to_thread` 收到字符串“接口规范”，在线程中试图调用字符串会触发 `TypeError`。正确写法传递函数对象，去掉内层括号。
:::

## 把同样的等待放进三种接口

PyCharm 右键运行 `web/f11_overlap.py`。每轮并发请求同一个地址两次。每次开始记 `+`，等待 40 毫秒，结束记 `-`。一组实测输出如下。

```text
/block      +-+- 83 ms
/cooperate  ++-- 48 ms
/worker     ++-- 43 ms
```

<<< @/../examples/web/f11_overlap.py#setup [web/f11_overlap.py]

第一行在事件循环内直接阻塞，第二次连开始标记都写不进去。第二行主动让出执行权，另一个请求趁机开始。第三行用普通 `def` 路由，框架将同步工作交给线程池，线程充足时也能重叠。机器调度会改变耗时和工作线程顺序，比较标记比断言毫秒数可靠。这个实验没有经过真实网络。

::: details 把同步数据库函数放进 async def 后，FastAPI 会替你切线程吗？
直接调用的普通辅助函数仍在调用线程上。已有同步 ORM 可以保留同步路由，或把包含创建、使用和关闭 Session 的完整工作交给受限线程池。换成异步驱动后，使用 `await session.execute(...)`，并发任务各用自己的 AsyncSession，详见 [SQLAlchemy 并发说明](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#using-asyncsession-with-concurrent-tasks)。

线程池和数据库连接池分别排队。增加线程却没有增加可用连接，可能只把等待从前者搬到后者。压测时分别记录等待借连接的时间、SQL 执行耗时和请求尾延迟。
:::

## 自己动手

在 PyCharm 调试 `f11_async.py`，先比较两条线程名。再把两个调用分别写成顺序的 `await`，关闭断点后比较等待时间，保持响应断言不变。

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
