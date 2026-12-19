# 协程与事件循环

给一次检索补充两份独立信息，例如标题和权限摘要。两次 I/O 是否会重叠，取决于它们什么时候开始执行。

## 从调用到调度

<<< @/../examples/engineering/e10_asyncio.py [engineering/e10_asyncio.py]

```text
顺序
开始 A
结束 A
开始 B
结束 B
并发
开始 A
开始 B
结束 A
结束 B
['A', 'B']
```

这是一次常见的执行顺序。第一轮 A 暂停时，`main` 也在等 A，B 还没被调用。第二轮 A 暂停时，B 已经可以运行。约 20 毫秒后两者先后恢复。判断等待有没有重叠，关键看“开始 B”是否出现在“结束 A”之前。

`async def` 定义协程函数。直接调用得到协程对象，函数体要等到被等待或调度后才运行。`asyncio.run` 在这个独立脚本里负责建立并关闭事件循环。

顺序部分先等 A 结束，再启动 B。`gather` 会调度两个协程，等待它们都成功，然后**按传入的顺序**组装结果。即使 B 先结束，结果中 A 仍排第一个。

## 亲自区分协程对象、任务和结果

把并发数量降到一个，专门观察什么时候开始执行函数体。下面这段代码可以单独运行。

```python
import asyncio


async def fetch(name: str) -> str:
    print("开始", name)
    await asyncio.sleep(0.02)
    print("结束", name)
    return name


async def observe():
    pending = fetch("文档")
    print("1 已创建协程")
    task = asyncio.create_task(pending)
    print("2 已交给循环")
    result = await task
    print("3 已拿到结果", result)


asyncio.run(observe())
```

使用本课程的默认事件循环时，先看到 1、2，然后是“开始 文档”和“结束 文档”，最后是 3。把断点放到 `result = await task`，点 Step Over 后再看 `result`。

- `pending` 是等待执行的协程对象。只创建它就离开，会收到 `coroutine was never awaited`。
- `task` 是事件循环调度的任务。可以在另一个协程里等待，也可以发出取消请求。它不会为本次调用新建一条线程。
- `result` 才是最终的业务值。已执行完的同一个协程对象不能反复等待。如果多个地方要共享一次执行，保存 Task，或先拿到结果再传递。

熟悉 `CompletableFuture` 的话，尤其要注意创建时机。调用 Java 的 `supplyAsync` 会提交执行，单独调用这里的 `fetch` 只获得一个协程对象。

## 一段慢代码能拖住所有请求

`await asyncio.sleep(...)` 会把控制权交回事件循环，让别的任务前进。把它换成同步的 `time.sleep(...)` 会占住运行循环的线程。接 FastAPI 时也一样，在异步函数里优先使用 `httpx.AsyncClient`，旧同步库可先考虑 `asyncio.to_thread`。

::: warning 旧教程中的 asyncio.wait
Python 3.11 起，`asyncio.wait` 不能直接接收协程对象。若确实需要等待一组任务并区分完成和未完成，先用 `asyncio.create_task` 创建任务。只需并发取回结果时本例的 `gather` 更直接。
:::

## 从创建协程到关闭分页流

假设上游共有三页，用户看到第二页就停止。每取一页前都需要等待网络。下面用 `sleep(0)` 代表一次交出执行权，用 `finally` 的输出表示资源释放。

<<< @/../examples/engineering/e10a_pages.py [engineering/e10a_pages.py]

```text
第 1 页
第 2 页
已释放分页资源
离开读取范围
```

1. 调用 `main()` 产生协程对象。`asyncio.run` 管理一次顶层运行，创建事件循环、调度主协程，退出时完成异步生成器和默认执行器的清理并关闭循环。已有事件循环的 Web 处理函数中直接 `await`，不要嵌套 `asyncio.run`。
2. 含有 `yield` 的 `async def pages` 是异步生成器函数。调用返回可异步迭代的对象。每轮 `async for` 请求下一项，遇到 `yield` 后把控制权交给消费者。消费端尚未请求下一页时，生成器不会主动拉取它。
3. `break` 停止迭代。`aclosing` 在退出作用域时等待生成器的 `aclose()`，清理发生在最后一条打印之前。单靠 `break` 无法保证清理时点。

::: details 调度题 · 每次 yield 前都做两秒同步读取，会发生什么？
事件循环线程在这两秒里无法运行其他就绪任务。仅把函数声明成异步不会消除阻塞。已有同步 I/O 函数 `read_page` 时可写 `page = await asyncio.to_thread(read_page, number)`。取消等待不会强制终止已运行的线程，读取函数仍需自己的超时。纯 Python 重计算还要考虑进程池。

若希望分页和另一项任务同时推进，应创建任务并管理其生命周期。顺序写两个 `await` 会先等待第一个完成，且等待已经就绪的结果未必会切换任务。
:::

::: details 自测 · 如果先创建 A 和 B 两个 Task，再依次 await 它们，等待能重叠吗？
能。两次 `create_task` 都在第一次等待前提交，当前协程让出控制权后，两项任务都可以推进。单独写两次 `await fetch(...)` 时，第二个协程要等第一个返回才创建。
:::

## 自己动手

在 PyCharm 新建 `practice_task.py` 运行第二个脚本，先确认 1、2 和“开始”的位置。再回到 `e10_asyncio.py` 做下面的对照实验。

把 A 的等待时间改成 0.05 秒，B 改成 0.01 秒。先预测第二轮的结束顺序与结果列表，再运行。

::: details 展开参考解法与验收结果
第二轮应先结束 B，再结束 A，结果仍是 `['A', 'B']`。若用 `asyncio.as_completed` 按完成顺序消费，需显式跟踪结果属于哪份文档。
:::

延伸阅读 · [Python 3.12 协程与任务](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html)
