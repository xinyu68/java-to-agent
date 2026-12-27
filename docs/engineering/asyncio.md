# 协程与事件循环

一份检索结果还缺两条信息，A 是文档标题，B 是权限摘要。上章用了两个线程，一个等 A，另一个等 B。如果只有一个线程，等 A 时它能不能先去发 B？

可以，前提是请求发出后，代码能停在等待的地方，把这条线程让出来。等响应到了，代码还能回到刚才的位置继续运行。Python 用**协程**来描述这样一段可以暂停、恢复的执行过程。

## 从调用到调度

先看一个只查标题的函数。原来用 `def` 定义普通函数，在前面加上 `async`，这里就得到一个**协程函数**。调用它会先得到一个**协程对象**，里面记录了要执行的函数和这次传入的参数。

标准库 `asyncio` 负责安排异步代码运行。在独立脚本中，`asyncio.run(...)` 接收一个协程对象，运行它，等它结束后把返回值交出来。

```python
import asyncio


async def fetch(name):
    print("开始查询", name)
    return "部署手册"


pending = fetch("标题")
print("已经调用 fetch")
title = asyncio.run(pending)
print("拿到", title)
```

```text
已经调用 fetch
开始查询 标题
拿到 部署手册
```

明明 `fetch("标题")` 写在前面，为什么先打印“已经调用 fetch”？

| 执行到这里 | 发生的事情 |
|---|---|
| `pending = fetch("标题")` | 创建协程对象，函数体里的 `print` 还没执行 |
| `print("已经调用 fetch")` | 主程序继续向下执行 |
| `asyncio.run(pending)` | 开始运行协程，打印“开始查询 标题”，从 `return` 得到字符串 |
| `title = ...` | 左边的变量接到 `"部署手册"` |

如果代码停在第一步，创建后一直没有运行这个协程，可能会看到 `coroutine ... was never awaited` 警告。常见原因是把 `pending` 当成了查询结果。

`asyncio.run` 在这里创建并管理一个**事件循环**。可以把它的工作分成三步来读，运行一个已经准备好的任务，遇到需要等待的操作就去运行别的任务，等网络或定时器通知它以后再安排原任务继续。这个安排执行时机的过程叫**调度**。脚本结束时 `asyncio.run` 也会做清理并关闭循环。

下面每段程序都是独立脚本。在 PyCharm 中可以用普通的 `.py` 文件运行。文件名宜用 `read_titles.py` 之类的业务名，叫 `asyncio.py` 可能让 `import asyncio` 导入当前文件。

## 两次 await 为什么还是先 A 后 B

在一个协程里等待另一个异步操作，用 `await`。读 `value = await fetch("A")` 时，先算右边，等 `fetch` 交出结果，才给 `value` 赋值。当前协程在结果回来之前走不到下一行。

`asyncio.sleep` 是能让协程暂停的等待。这里的 `await asyncio.sleep(0)` 让当前任务交出一次执行权，给其他任务一次运行机会。它用来表示代码可以停在这里，不需要真的等一个网络请求。

```python
import asyncio


async def fetch(name):
    print("开始", name)
    await asyncio.sleep(0)
    print("结束", name)
    return name


async def main():
    title = await fetch("A")
    permission = await fetch("B")
    print(title, permission)


asyncio.run(main())
```

```text
开始 A
结束 A
开始 B
结束 B
A B
```

`main` 在等 A。A 虽然交出了执行权，这时连 `fetch("B")` 这行都还没走到，事件循环自然没法安排 B。直到 A 返回，`title` 收到字符串 `"A"`，程序才创建 B 的协程对象。

如果第二步必须用第一步返回的编号，像这样顺序等待就很合适。标题和权限摘要都只依赖已知的文档编号，才有机会一起查。

<a id="亲自区分协程对象、任务和结果"></a>

## 协程对象、任务和结果

要让事件循环单独安排一个协程，可以在运行中的循环里用 `asyncio.create_task(...)`。它把协程交给循环，返回一个 **Task**，也就是任务对象。创建方能先去安排其他工作，稍后用 `await task` 取回这一次执行的结果。

```python
import asyncio


async def fetch(name):
    print("开始", name)
    await asyncio.sleep(0)
    print("结束", name)
    return name


async def main():
    pending = fetch("文档")
    print("1 已创建协程")
    task = asyncio.create_task(pending)
    print("2 已交给循环")
    result = await task
    print("3 已拿到结果", result)
    print("4 再看一次", await task)


asyncio.run(main())
```

```text
1 已创建协程
2 已交给循环
开始 文档
结束 文档
3 已拿到结果 文档
4 再看一次 文档
```

本书使用 Python 3.12 的默认调度方式。`main` 提交任务后继续打印第 2 行。走到 `await task`，它需要结果了，任务才获得机会开始执行。

| 名字 | 代表什么 | 下一步能做什么 |
|---|---|---|
| `pending` | 本次调用产生的协程对象 | 直接等待它，或者把它交给任务运行一次 |
| `task` | 负责这次执行的任务 | 等待结果、查询是否结束、请求取消 |
| `result` | 字符串 `"文档"` | 当普通业务数据使用 |

第 4 行再次等待的是**同一个任务**，已经完成的任务直接给出原结果，所以没有第二条“开始 文档”。已经运行完的原协程对象 `pending` 不能再执行一次，否则会遇到 `cannot reuse already awaited coroutine`。等待已有结果时也未必发生任务切换。

Java 的 `CompletableFuture.supplyAsync` 调用时就提交工作。这里比较接近“提交”的一步是 `create_task`。任务由事件循环安排，创建一个任务并不会为它新开一个线程。

## 用 gather 等两次查询，B 先结束时谁排在前面

先创建 A 和 B 两个任务，再依次等待它们，两者就都有机会在第一段等待期间推进。对于一组只需要汇总结果的独立查询，`asyncio.gather(...)` 把这两件事合在了一起。传入多个协程时，它会把它们安排成任务。全部成功后，`await` 拿到的是一个**按传入顺序排列**的列表。

为了让完成顺序清楚可见，下面让 A 明确等到 B 完成再返回。和上章的线程信号类似，`asyncio.Event()` 创建一个供协程共享的信号。`await signal.wait()` 在信号还没发出时暂停当前任务，`signal.set()` 发出信号。信号如果已经发过，后来的等待会直接通过。

- `started` 由 A 发出，B 收到就可以继续。
- `release` 由 B 发出，A 收到才能结束。

<<< @/../examples/engineering/e10_order.py [engineering/e10_order.py]

```text
A 等待
B 完成
A 完成
['A', 'B']
```

A 执行到 `await release.wait()` 时，B 已经交给循环，可以前进。B 发完信号并返回以后，A 才从等待处继续。最后 `first(...)` 的返回值仍占列表第一个位置。因此代码可以按固定位置取标题和权限，无需猜测哪次请求快。

如果这里写成先 `await first(...)`，等它结束才调用 `second(...)`，A 永远等不到 B 的信号。这正是“先提交两项再等”和“做完一项再做下一项”的差别。

配套程序 `engineering/e10_asyncio.py` 用两次各约 20 毫秒的等待对比这两种写法。顺序版的“开始 B”出现在“结束 A”之后。并发版在 A 暂停时就有机会开始 B。哪一项先完成受实际时机影响，输出列表仍是 `['A', 'B']`。

::: details 一项失败、需要先处理快结果时怎么选

默认的 `gather` 会把先收到的异常传给等待它的调用方，其余任务不会仅仅因为这一次失败而自动取消。如果调用方也立刻退出，脚本末尾 `asyncio.run` 清理未完成任务时可能又取消它们。这是两个不同的时机。下一章会用 `TaskGroup` 表达“一项出错时，让同组工作停下并完成清理”。

如果要先处理已经完成的项，Python 3.12 可以用普通 `for` 遍历 `asyncio.as_completed(...)`，再对每次取到的协程用 `await` 取得结果。结果中带上文档编号就知道它属于谁。

需要区分已完成和未完成的任务时还有 `asyncio.wait`。从 Python 3.11 起它不能直接接收裸协程对象，需先创建 Task。这一点和 `gather` 不同。
:::

## 一段慢代码能拖住所有请求

`await asyncio.sleep(2)` 让当前任务暂停约两秒。同步的 `time.sleep(2)` 会占住当前线程两秒。假如这条线程正在跑事件循环，同一循环上的其他任务即使收到了响应，也要等它回来才有机会处理。

如果已有一个只能同步调用的读取函数，可以用 `asyncio.to_thread` 把这次调用交给工作线程。第一个参数是函数本身，后面才是调用它时要传的参数。

```python
import asyncio
from time import sleep


def read_page(number):
    sleep(0.03)
    return f"第 {number} 页"


async def main():
    page = await asyncio.to_thread(read_page, 2)
    print(page)


asyncio.run(main())
```

```text
第 2 页
```

`read_page, 2` 这个写法值得注意。如果写成 `read_page(2)`，Python 会先在当前线程里把参数算出来，阻塞早就发生了。`to_thread` 适合把旧的同步 I/O 移出去。取消等待的协程不能强制停掉已经运行的工作线程，读取函数仍需要自己的超时。纯 Python 重计算还要考虑上章的进程池。

## 复用 AsyncClient 请求两页 {#async-client}

前面的 [HTTPX](./httpx) 用同步客户端取响应。异步客户端叫 `httpx.AsyncClient`。这里仍然使用 HTTPX 0.28.1，`MockTransport` 把请求交给本地的 `respond` 函数，整个过程离线完成。

两处新写法对应两个可能需要等待的动作。`async with` 允许进入和退出一段代码时等待异步操作，客户端会在离开这个范围时关闭。`await client.get(...)` 等请求返回，把响应对象交给 `response`。本例调用的是普通 `get`，拿到响应时正文已经读完，下面的 `raise_for_status()` 和 `json()` 都可以直接调用。

这里把固定的地址前缀交给 `base_url`，每次请求只写路径 `/docs` 和页码。`example.invalid` 是示例地址，模拟传输会在程序内部直接给出响应。

<<< @/../examples/engineering/e10_offline.py [engineering/e10_offline.py]

```text
['目录 1', '目录 2']
True
```

沿着第一页的编号读一遍。

1. `fetch(client, 1)` 把数字 `1` 放进查询参数 `page`。HTTPX 组装出的地址以 `/docs?page=1` 结尾。
2. `respond` 收到请求，从地址里取出的是文字 `"1"`，所以 `"目录 " + page` 得到 `"目录 1"`。
3. `response.json()` 读出字典，`["title"]` 取到标题。第二页也走同一条路径，两个任务共用一个客户端。
4. 两次调用都成功后，`gather` 交出列表。到 `print(client.is_closed)` 时已经离开 `async with`，所以是 `True`。

这里用本地应答展示参数、返回值和关闭时机，无法用它测网络加速。实际服务通常在更长的范围内复用客户端，让请求复用连接，并在所有使用者结束后关闭。后面在 FastAPI 的异步处理函数里已经有事件循环，直接用 `await`，同一线程里不能再嵌套 `asyncio.run`。

## 从创建协程到关闭分页流

刚才一次就要两页。如果上游共有三页，用户看到第二页就够了，能让第三页从未发出请求吗？

前面用过 `yield` 逐项交出数据。`async def` 中含有 `yield` 时，定义的是**异步生成器函数**。调用 `pages()` 得到一个能逐项异步读取的对象。它用 `async for` 消费，每轮要下一项时都允许等待。`AsyncIterator[str]` 是它的类型说明，表示每次交出一个字符串。

下面还用到了 `contextlib.aclosing`。它把异步生成器的使用范围包起来，退出 `async with` 时会等待生成器的关闭方法 `aclose()` 执行完。这样提前停止读取时也知道资源在什么时候释放。

<<< @/../examples/engineering/e10a_pages.py [engineering/e10a_pages.py]

```text
第 1 页
第 2 页
已释放分页资源
离开读取范围
```

第一次循环去要第 1 页，`pages` 在 `yield` 处交出文字，随后停在这里。下一轮才会继续取第 2 页。`break` 让消费者退出循环，因此没有人再去要第 3 页。单靠 `break` 无法保证立刻执行生成器里的清理代码。

接着退出 `async with`，`aclosing` 关闭生成器，里面的 `finally` 先打印“已释放分页资源”。最后才轮到外面的“离开读取范围”。如果只读一页就退出，输出中会少“第 2 页”，清理和离开这两行仍按原顺序出现。

到这里，一条线程已经能安排多个请求。接下来如果一次来 100 份文档，下游只允许同时读取两份，程序还要决定谁先等、最多等多久。下一章讲[并发上限、超时与取消](./bounds)。

延伸阅读 · [Python 3.12 协程与任务](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html) · [异步生成器的关闭](https://docs.python.org/zh-cn/3.12/library/contextlib.html#contextlib.aclosing) · [HTTPX 异步客户端](https://www.python-httpx.org/async/) · [模拟传输](https://www.python-httpx.org/advanced/transports/#mock-transports)
