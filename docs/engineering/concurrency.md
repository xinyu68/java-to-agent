# 线程、进程与 GIL

前面一次请求只取一份文档。现在目录里有四个编号，查每份文档的标题大约要等 30 毫秒。第一个请求还没回来，能先把第二个发出去吗？

先看这四次等待发生在哪里。下面用标准库 `time` 里的 `sleep` 代替网络等待。参数的单位是秒，`0.03` 秒就是 30 毫秒。程序不访问网络。

```python
from time import sleep


def read_meta(doc_id):
    sleep(0.03)
    return f"doc-{doc_id}"


titles = []
for number in range(4):
    title = read_meta(number)
    titles.append(title)

print(titles)
```

```text
['doc-0', 'doc-1', 'doc-2', 'doc-3']
```

第一次循环时，`number` 是 `0`。程序停在 `sleep`，等 `read_meta(0)` 返回，才会把 `"doc-0"` 添进列表。下一次循环这才开始。四次等待排成一串，光等待就需要大约 120 毫秒。这叫**串行**。

等待网络响应、磁盘读写，都属于等待输入输出，常写成 **I/O**。这段时间里，处理器（CPU）可以去做别的事。这里只有一条执行路线，代码也没安排其他事，所以只好等。

## 线程如何重叠等待

一个运行中的 Python 程序通常从一个**进程**开始。进程里负责一条执行路线的叫**线程**。同一进程里的几个线程可以读到同一份列表，也可以各自调用 `read_meta`，每次调用有自己的 `doc_id`。

标准库的 `ThreadPoolExecutor` 能替我们管理一组工作线程，这就是**线程池**。`max_workers=2` 表示最多同时用两个工作线程。这里的 `with` 让线程池在退出时等已提交的工作结束，随后回收资源。

前面循环里反复执行的 `read_meta(number)`，可以交给线程池的 `map` 来安排。它接收一个函数和一组输入，每个输入都会单独调用一次函数。

```python
from concurrent.futures import ThreadPoolExecutor
from time import sleep


def read_meta(doc_id):
    sleep(0.03)
    return f"doc-{doc_id}"


with ThreadPoolExecutor(max_workers=2) as pool:
    titles = list(pool.map(read_meta, range(4)))

print(titles)
```

```text
['doc-0', 'doc-1', 'doc-2', 'doc-3']
```

`pool.map(read_meta, range(4))` 可以拆开读。

- 第一项 `read_meta` 是要调用的函数。这里没加括号，函数会交给线程池去调用。
- 第二项给出 `0、1、2、3` 四个输入。线程池分别安排 `read_meta(0)` 到 `read_meta(3)`。
- `map` 返回能逐项取结果的迭代器。`list(...)` 按**输入顺序**收集它们。轮到的结果还没就绪，收集结果的线程就在这里等。

输出和上一段完全相同。变化在等待期间。假设两条线程一开始就可用，忽略启动和调度开销，一种可能的安排如下。

| 时间示意 | 工作线程一 | 工作线程二 |
|---|---|---|
| 0–30 毫秒 | 等编号 0 | 等编号 1 |
| 30–60 毫秒 | 等编号 2 | 等编号 3 |

四次等待仍然各占 30 毫秒，经过的时间却只有约 60 毫秒。几件工作在同一段时间内都有进展，叫**并发**。如果两个 CPU 核心在同一时刻各自执行计算，才涉及计算的**并行**。上面的收益光靠重叠等待就能得到。

前面讲过[连接池](./pool)。假设一次请求独占一条连接，四条工作线程也得看能拿到几条连接。

| 工作线程上限 | 可用连接数 | 同时能发出的请求 | 四次请求的理想等待时间 |
|---|---|---|---|
| 1 | 4 | 1 | 4 轮，约 120 毫秒 |
| 2 | 4 | 2 | 2 轮，约 60 毫秒 |
| 4 | 4 | 4 | 1 轮，约 30 毫秒 |
| 4 | 2 | 2 | 2 轮，约 60 毫秒 |

最后一行多出的线程会等连接。真实服务还有建连、传输和调度开销。配套的 `engineering/e09_concurrency.py` 保留了四个线程和串行两种计时，首行 `True` 表示两份结果一致，第二行才是那次运行各自花的秒数。

## map 和 as_completed，第一份最慢时谁先返回

假设四份同时开始，第一份需要 90 毫秒，后三份只需要 10 毫秒。`map` 要先交付第一份。即使后三份都已经读完，调用方也要等到约第 90 毫秒才能看见首条结果。

想把先到的结果先展示出来，可以把提交和取回分开。先认识单份工作。

`pool.submit(read_meta, 3)` 让线程池执行 `read_meta(3)`，立即交回一个 **Future** 对象。它代表这一次调用。调用 `future.result()` 会等待这次调用结束，成功时拿到返回值，失败时在这里重新抛出工作线程中的异常。

```python
from concurrent.futures import ThreadPoolExecutor


def read_meta(doc_id):
    if doc_id < 0:
        raise ValueError("编号不能小于 0")
    return f"doc-{doc_id}"


with ThreadPoolExecutor(max_workers=2) as pool:
    good = pool.submit(read_meta, 3)
    bad = pool.submit(read_meta, -1)
    print(good.result())
    try:
        print(bad.result())
    except ValueError as error:
        print("读取失败", error)
```

```text
doc-3
读取失败 编号不能小于 0
```

即使 `bad` 先失败，主线程也先执行 `print(good.result())`。第二个 `print` 在求参数时遇到异常，执行流程跳到 `except`。只提交工作却从不检查返回的 Future，可能漏掉这次失败。

现在用 `as_completed` 逐个取出已经完成的 Future。为了让 B 一定先完成，下面加一个线程之间能共用的信号 `Event`。信号起初没发出，`release.wait()` 会让调用它的线程等着，`release.set()` 发出信号，解除等待。

```python
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event


def read_first(release):
    release.wait()
    return "A"


def read_second():
    return "B"


release = Event()
with ThreadPoolExecutor(max_workers=2) as pool:
    first = pool.submit(read_first, release)
    second = pool.submit(read_second)
    for done in as_completed([first, second]):
        print(done.result())
        release.set()
```

```text
B
A
```

A 在等信号，B 没有这个限制。循环第一次拿到 B，打印以后发信号，A 才能返回。第二次发同一信号没有额外效果。真实下载只需要按完成情况收结果，示例里的信号是为了确定先后关系。

这段代码需要第二个工作线程。若只有一个线程，它运行 A 时会等待信号。B 得等 A 退出才能开始，主线程又得等有结果才发信号，三方就这样一直等下去。这种互相等待叫**死锁**。

## 和 Java 线程池有什么区别

Java 的 `ExecutorService.submit` 和这里的 `submit` 都能提交任务，Java 的 `Future.get()` 在这里大致对应 `future.result()`。差异在于工作线程执行的代码。

本教程使用常规 CPython 3.12。Python 源代码会被编译成解释器执行的指令，称为**字节码**。同一解释器里的线程要先拿到一把锁才能执行 Python 字节码。这把锁叫**全局解释器锁**，英文简称 **GIL**。

- 等待网络、执行 `sleep` 时，线程通常会释放 GIL，另一个线程可以执行 Python 代码。
- 持续用 Python 循环做乘法和求和，多个线程要轮流拿这把锁。加四个线程很难让这段计算同时用满四个核心。
- 有些用 C 等语言实现的库在计算时也会释放 GIL，甚至内部已启用多个线程。这类工作要看具体实现和测量结果。

GIL 也没替业务数据加锁。像“先读旧计数，等一次请求返回，再把旧值加一写回”这样的操作，两个线程都可能读到旧值 `0`，最后都写回 `1`。本章让工作线程只返回标题，统一由主线程收集，避开了多个线程同时修改同一份业务状态。

## 用同一批输入比较两个执行器

如果耗时都在 Python 计算上，可以让几个**进程**分担。每个工作进程都有自己的解释器和内存。`ProcessPoolExecutor` 提供和线程池相似的 `map`，会把输入传给工作进程，再把结果传回来。

下面的 `checksum` 只是一个方便核对的算式。它从 `0` 算到 `n - 1`，把每个数的平方除以 97 后的余数加起来。输入 `3` 时，三项分别是 `0、1、4`，和为 `5`。

工作函数定义在文件最外层。建池和打印放进 `if __name__ == "__main__":`，只有直接运行这个文件时才会执行。这段适合作为独立的 `.py` 文件在 PyCharm 中运行。Windows 上启动子进程会重新导入主模块，入口判断可以避免子进程导入时再次建池。

<<< @/../examples/engineering/e09_results.py [engineering/e09_results.py]

```text
串行 [5, 0, 14]
线程 [5, 0, 14]
进程 [5, 0, 14]
```

这里的 `expected` 先给出标准答案。两个池都把 `3、1、4` 分别传给同一个函数，收集结果时第一个位置永远对应输入 `3`。三行相同只能说明算出的值一致，无法说明哪一种更快。

进程间要把参数和返回值转换成能传输的数据，再在另一端还原，叫作**序列化和反序列化**。传少量编号很合适。传很大的正文可能很贵，打开的数据库连接、局部函数或匿名函数也不适合直接交给进程池。

::: details 怎样读配套计时程序中的结果

`engineering/e09a_cpu.py` 把输入放大到 `[150_000, 250_000, 150_000, 250_000]`。串行结果为 `[7199843, 11999819, 7199843, 11999819]`。两个执行器各自那一行的 `True` 表示结果与串行相同，最后一列是秒数。

一次性导入要算上创建进程、导入模块、传送数据、执行计算和回收进程的时间。小任务里启动开销有时比计算本身还大。长期运行的服务如果复用同一个池，第一批有启动成本，后续批次可以单独比较。把多份小工作凑成一批传输也能减少往返次数。

Python 3.12 的 `Executor.map` 会先收集输入并提交工作。`max_workers=2` 限制同时工作的线程或进程数量，输入有一百万项时，已经提交却还在等待的工作仍可能很多。后面的[有界队列](./queue)会让上游也适时停下来。
:::

回到查标题这件事。现成的同步客户端会一直等到请求返回，几个工作线程就能重叠等待。如果客户端本身就能在等待时暂停、收到结果再接着运行，一条线程也能照看多个请求。下一章从一次普通的函数调用开始看[协程与事件循环](./asyncio)。

延伸阅读 · [Python 3.12 执行器与 Future](https://docs.python.org/zh-cn/3.12/library/concurrent.futures.html) · [线程与事件](https://docs.python.org/zh-cn/3.12/library/threading.html#event-objects)
