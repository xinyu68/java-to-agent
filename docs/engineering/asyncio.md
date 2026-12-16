# 协程与事件循环

给一次检索补充两份独立信息，例如标题和权限摘要。两次 I/O 是否会重叠，取决于它们什么时候开始执行。

## 从调用到调度

<<< @/../examples/engineering/e10_asyncio.py [engineering/e10_asyncio.py]

`async def` 定义协程函数。直接调用得到协程对象，函数体要等到被等待或调度后才运行。`asyncio.run` 在这个独立脚本里负责建立并关闭事件循环。

顺序部分先等 A 结束，再启动 B。`gather` 会调度两个协程，等待它们都成功，然后**按传入的顺序**组装结果。看 Run 面板，第二轮应先后打印两个“开始”，再打印“结束”。用日志顺序比单看耗时更容易理解。

## 亲自区分协程对象、任务和结果

在 `engineering` 新建 `practice_task.py`。沿用这一章的 `fetch`，从同一目录的文件导入它。由于原脚本用入口保护包住了 `asyncio.run`，导入时不会自动执行原来的实验。

```python
import asyncio
from e10_asyncio import fetch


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

## 自己动手

把 A 的等待时间改成 0.05 秒，B 改成 0.01 秒。先预测第二轮的结束顺序与结果列表，再运行。

::: details 展开参考解法与验收结果
第二轮应先结束 B，再结束 A，结果仍是 `['A', 'B']`。若用 `asyncio.as_completed` 按完成顺序消费，需显式跟踪结果属于哪份文档。
:::

延伸阅读 · [Python 3.12 协程与任务](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html)
