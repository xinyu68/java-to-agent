# 并发上限、超时与取消

导入文档时，下游只允许两个请求同时读取。A、B 已经发出，C 还在排队。业务说“一份最多等 80 毫秒”，这句话有两种读法。C 是从排队那一刻开始算，还是从真正拿到名额开始算？

这会直接改变 C 的结果。先看名额怎么拿到、什么时候归还，然后再把计时放进去。

## 给等待画清边界

标准库里的 `asyncio.Semaphore` 叫**信号量**。创建时给它一个数字，就有了对应数量的可用名额。这里先只设一个，给它取名 `gate`。

进入 `async with gate` 时申请一个名额。有空位就立即进去，没空位就暂停当前任务，等其他任务归还。离开缩进范围时会自动归还，包括提前 `return` 和抛出异常的情况。`gate.locked()` 回答的是“这会儿再申请一个需要等吗”。

```python
import asyncio


async def main():
    gate = asyncio.Semaphore(1)
    print("进入前", gate.locked())
    async with gate:
        print("读取中", gate.locked())
    print("离开后", gate.locked())


asyncio.run(main())
```

```text
进入前 False
读取中 True
离开后 False
```

读到 `True` 时，唯一的名额已经分出去了。如果初始有两个名额，一个任务在读取时还有一个可用，`locked()` 仍是 `False`。它无法告诉我们到底有几个请求在运行，也无需先查再申请，`async with gate` 会处理申请时的等待。

有了两个名额之后，所有任务要共用**同一个**信号量。要是每次调用读取函数时都各建一个，三份文档就有了三套互不相干的名额。

## TaskGroup 怎样等三个任务结束

上章用 `create_task` 提交单个任务。这里要让同一批的任务有共同的结束位置。`asyncio.TaskGroup()` 创建一个任务组，`group.create_task(...)` 把协程交给这个组。离开 `async with asyncio.TaskGroup()` 时，调用方会等待同组任务结束。

任务已经成功完成时，`task.result()` 可以直接取出它的返回值。对还没完成的 asyncio 任务调用这个方法会报 `InvalidStateError`。它和线程池里可以阻塞等待的 `future.result()` 有区别。

```python
import asyncio


async def read(name, gate):
    async with gate:
        await asyncio.sleep(0)
        return f"{name} 完成"


async def main():
    gate = asyncio.Semaphore(2)
    tasks = []
    async with asyncio.TaskGroup() as group:
        for name in ["A", "B", "C"]:
            task = group.create_task(read(name, gate))
            tasks.append(task)

    for task in tasks:
        print(task.result())


asyncio.run(main())
```

```text
A 完成
B 完成
C 完成
```

这段程序创建了三个任务，进入 `read` 里那段受限制的代码的任务最多有两个。每个任务在 `await asyncio.sleep(0)` 暂停时仍然占着自己的名额，离开 `async with gate` 才会腾出来。

打印顺序也有原因。`tasks` 依次放进 A、B、C 三个任务对象。第二个循环已经和 `async with` 对齐，说明整个任务组已经退出。这个循环沿着列表读结果，无法从打印顺序推断实际完成顺序。

这里限制的是**同时在读取的数量**。请求如果很快，两个名额一秒之内也能轮换许多次。下游若另有限制“每秒最多两次请求”，还需要按时间控制发出请求的速度。

## 到了时间，哪一行会先执行

`asyncio.timeout(秒数)` 给一段异步操作设置时间预算。操作按时完成，程序就继续往下走。到了期限还没完成，计时器会请求当前任务停下来。任务能暂停时就有机会接到这个请求，清理代码仍会执行。

先用一个已经用完的预算 `0`。在 Python 3.12 里，超时信号会在事件循环下一次获得控制权时送达。下面的 `await asyncio.sleep(0)` 恰好让出执行权。`finally` 无论成功还是异常都会执行，`except TimeoutError` 接住的是退出计时范围之后的超时。

```python
import asyncio


async def main():
    try:
        async with asyncio.timeout(0):
            try:
                print("开始读取")
                await asyncio.sleep(0)
                print("读完了")
            finally:
                print("关闭读取资源")
    except TimeoutError:
        print("这份文档超时")


asyncio.run(main())
```

```text
开始读取
关闭读取资源
这份文档超时
```

第一行证明进入了计时范围。执行到 `await` 时任务被打断，“读完了”没有出现。内层 `finally` 先运行，离开 `async with` 后，外层才收到 `TimeoutError`。如果这段范围里只有一串很长的同步计算，事件循环连送达超时请求的机会都没有。所以写上 80 毫秒，也无法保证第 80 毫秒时所有清理已经结束。

## C 的 80 毫秒从哪一行开始

把信号量和时间预算放在一起，只看谁包在外面，就能知道排队花的时间算不算。

| 从外往里读的顺序 | 计时从什么时候开始 | 适用场景 |
|---|---|---|
| 先进入 `async with gate`，再进入 `async with asyncio.timeout(0.08)` | 已拿到名额 | 下游单次读取允许花 80 毫秒 |
| 先进入 `async with asyncio.timeout(0.08)`，再进入 `async with gate` | 开始申请名额之前 | 排队和读取合计只有 80 毫秒 |

配套程序 `engineering/e11_bounds.py` 采用第一种。A、B、C 分别需要 10、200、10 毫秒，有两个名额。每个任务在自己内部捕获 `TimeoutError`，把它转成“某份超时”这个普通返回值。下面按三项同时开始申请、A 和 B 先取得名额推算，忽略调度开销。

| 从提交起 | 占用名额的任务 | 发生的事 |
|---|---|---|
| 第 0 毫秒 | A、B | C 等名额，还没开始计时 |
| 第 10 毫秒 | B、C | A 返回，C 拿到名额，从现在开始计时 |
| 第 20 毫秒 | B | C 已读完 |
| 第 80 毫秒 | 无 | B 等不到响应，处理超时并归还名额 |

按输入顺序收集，得到 `['A 完成', 'B 超时', 'C 完成']`。即使只有一个名额，C 在前两项之后等了约 90 毫秒，等拿到名额仍能用自己的 80 毫秒完成读取。

回到两个名额，假设 C 需要 **75 毫秒**。它在第 10 毫秒拿到名额，第 85 毫秒能读完。只限制读取时，75 小于 80，所以成功。连排队一起算时，到第 80 毫秒就超时了。真实系统还要留出调度和清理的时间。

## 超时和取消不是同一件事

如果用户已经离开页面，调用方可能不想等到第 80 毫秒。这时可以调用 `task.cancel()` 向任务发出**取消请求**。任务在可中断的等待处收到一个 `asyncio.CancelledError` 异常。已经开始的工作可能需要先关闭文件或归还名额，发出请求后还要 `await task` 才知道它最后怎样结束。

这里用两个信号。`started` 表示读取已开始。`asyncio.Event().wait()` 等另一个没有人会发出的信号，模拟下游一直没有回复。

```python
import asyncio


async def read(started):
    try:
        print("开始读取")
        started.set()
        await asyncio.Event().wait()
    finally:
        print("读取已清理")


async def main():
    started = asyncio.Event()
    task = asyncio.create_task(read(started))
    await started.wait()
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("调用方确认取消")


asyncio.run(main())
```

```text
开始读取
读取已清理
调用方确认取消
```

`await started.wait()` 保证读取已经进入 `try`。如果在协程开始运行之前就取消它，里面的 `try` 根本没机会进入，也就看不到这段 `finally`。调用方只在等待自己取消的任务时处理这个结果。

前面的 `timeout` 到期时也会请求取消当前任务。计时范围**内部**会先经历取消，退出计时范围时，超时管理器把自己触发的取消转换为 `TimeoutError`。外部调用方发来的取消通常仍应向上传播，不宜把它当作“读取超时，稍后重试”。

读取函数只需清理时，用 `finally` 就够了。需要记录取消原因时，可以专门捕获 `asyncio.CancelledError`，记录后用单独的 `raise` 原样抛出。它继承自 `BaseException`，普通的 `except Exception` 不会接住它。强行吞掉取消还会干扰超时和任务组的收尾。

## 等待方放弃后，已经开始的工作怎样了

假设预览任务由另一个组件持有。页面只负责等它的结果，等待预算已经用光。`asyncio.shield` 把“取消这次等待”和“取消里面那个任务”分开。这里先用一道门挡住任务，最后显式开门并收取结果。

```python
import asyncio

async def preview(ready):
    await ready.wait()
    return "找到两篇"

async def main():
    ready = asyncio.Event()
    job = asyncio.create_task(preview(ready))
    try:
        async with asyncio.timeout(0):
            await asyncio.shield(job)
    except TimeoutError:
        print("不再等", job.done(), job.cancelled())
    ready.set()
    print(await job)

asyncio.run(main())
```

```text
不再等 False False
找到两篇
```

`Event` 初始是关着的，`wait()` 等 `set()` 把门打开。`timeout(0)` 在下一次事件循环调度时触发，省掉了靠睡眠猜顺序的步骤。两个 `False` 分别表示任务还没完成，也没有被取消。示例保留了 `job` 引用，并在最后等待它结束。直接等待尚未完成的任务通常会向它传递取消请求。

只在有明确持有方和结束条件时才需要这种隔离。这个任务还在当前进程内，进程崩溃后不会自己恢复。后续[跨语言流式接口](../hybrid/stream-relay)中的调查有独立任务编号和持久记录，恢复依据也不同。

## 同组有一项真的出错时

B 如果遇到无效编号，程序直接抛出 `ValueError`，任务组会请求取消尚未完成的 A，等 A 收尾，再把异常交给外层。组内可能有多项出错，Python 用 **ExceptionGroup** 把这类异常合在一起。`errors.exceptions` 可以取到这一组里的直接成员。

<<< @/../examples/engineering/e11_cancel.py [engineering/e11_cancel.py]

```text
B 失败
A 已清理
ValueError 无效编号
```

B 会等 A 开始后才报错，所以 A 一定已经进入了需要清理的范围。最后只有一个 `ValueError`，同组任务响应取消产生的 `CancelledError` 不会再被当作第二个业务错误列出来。实际业务中外层如果处理不了原始错误，还应继续向调用方报告。

这也解释了为什么前面 B 读取超时后，A、C 的结果还在。预期的超时已经在 B 内部转成普通结果。若把未处理的异常交给任务组，组内其他未完成工作就会收到取消请求。

## 把排队也算进 50 毫秒预算

还有一种常见场景。上层只给请求 50 毫秒，排队已花 40 毫秒，读取就只剩约 10 毫秒。各阶段如果重新申请 50 毫秒，耗时可能远超上层预期。

`asyncio.get_running_loop()` 返回当前事件循环。`loop.time()` 读取它的单调时钟，单位是秒，适合算经过的时间。假设读到 `12.000`，加上 `0.05` 得到 `12.050`，这就是**截止时刻**。`asyncio.timeout_at(deadline)` 接收这个时刻。需要跨函数传递时，传入同一个截止时刻，后面的函数就不会重新获得一整份预算。

下面的 `load` 把计时放在申请名额之外。`cleanup` 是两次调用共用的列表，每次离开已经进入的读取范围，就记一次 `"release"`。这一条记录代表业务清理，信号量名额由 `async with gate` 另行归还。

<<< @/../examples/engineering/e11b_deadline.py [engineering/e11b_deadline.py]

```text
超时 ['release'] 占用 False
排队超时 ['release']
占用 False
```

| 哪次调用 | 超时时停在哪里 | 为什么清理记录只有一条 |
|---|---|---|
| 第一次 | 已取得名额，在等下游响应 | 进入过内层 `try`，执行 `finally`，追加一条记录 |
| 第二次 | 外层先占住唯一名额，`load` 仍在排队 | 没进入内层 `try`，所以没有新记录 |

第二次超时以后，外层走出自己的 `async with gate`，最后一个 `False` 说明名额又能用了。若把这段 `timeout_at` 放到 `load` 内的 `async with gate` 里面，第二次调用会一直等下去。外层等 `load` 返回才归还名额，`load` 等拿到名额才开始计时，连超时都不会启动。

现在已经能把同时读取的数量控制在两个。还有一种开销没有限制住。一次创建十万个任务，即使只有两个在读，排队的任务本身也占内存。下一章用[有界队列](./queue)让上游按处理进度交出文档。

延伸阅读 · [信号量与事件](https://docs.python.org/zh-cn/3.12/library/asyncio-sync.html#semaphore) · [任务组和超时](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html#task-groups) · [取消任务](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html#task-cancellation)
