# 异步调用与并发控制

一个问题平均占用模型连接几秒，十个用户同时请求。接口使用了 async def，为什么连接池还是会耗尽？异步让任务能在等待时交出执行权，系统仍需决定允许多少任务同时占用资源。

## 观察同时工作的任务数

每个任务进入受保护的区段时加一，离开时减一。把 `Semaphore` 放在所有任务都拿到的同一个位置。

<<< @/../examples/labs/l16_concurrency.py [labs/l16_concurrency.py]

```text
[0, 10, 20, 30, 40]
峰值 2 剩余 0
```

五个协程一起提交，只有两个拿到许可。`sleep` 模拟等待上游，并没有释放信号量。`gather` 按传入顺序汇总结果。`finally` 保证局部计数在异常时也能回落，`async with slots` 负责归还许可。

## 放到 FastAPI 的生命周期里

1. 启动时创建可复用的异步模型客户端和进程内信号量。不要在每个请求内部都重新建一个上限为 4 的信号量。
2. 将整体超时放在获取许可之前，使排队时间也算在内。高峰期还要限制队列长度，必要时早点返回繁忙。
3. 流式接口在实际消费流的过程中持有许可。若创建完生成器就释放，仍可能有大量活跃连接。
4. 关闭上游流并释放许可。取消信号要继续传播。应用关闭时再关闭共享客户端。

Java 服务里会区分线程池、HTTP 连接池和下游限额。这里也一样。一个进程限制 4 个并发，启动 3 个独立进程时就可能有 12 个。它也不能精确保证每分钟的请求数或 Token 数。

## 同步查库放在哪里

综合实战沿用第三篇的同步 SQLAlchemy。它把一次短查询交给线程池，在同一个工作线程中创建和关闭 Session，取出正文后才等待模型。不要跨线程共享同一个 Session，也不要持有数据库事务等待几十秒的生成过程。取消协程未必能中止已经开始的同步工作，数据库自身也要有时限。

::: details 自测 · 把 asyncio.timeout 放在拿到许可之后，会漏算什么？
排队等待信号量的时间。用户感知的总延迟可能远高于配置值，尤其在下游变慢时。
:::

::: details 面试追问 · 为什么服务加了实例，下游限流反而变多？
新实例各自创建了连接池和信号量，集群总体请求量可能超过共享配额。按实例分配预算或在统一出口限流，再分别观察排队时长和上游 429。
:::

## 自己动手

在 PyCharm 中运行 `labs/l16_concurrency.py`。先改成一个许可，再把 sleep 增大到 0.1、总时限改为 0.02。捕获超时后检查 active。

::: details 展开参考解法与验收结果
一个许可时峰值变为 1。在 `async with asyncio.timeout(0.02)` 外捕获 TimeoutError，打印 active 应为 0。不要在任务中吞掉 CancelledError，否则可能造成超时逻辑失效。
:::

**流式输出与异步处理** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [Python 3.12 协程与任务](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html) · [OpenAI Python SDK](https://github.com/openai/openai-python) · [延迟优化](https://developers.openai.com/api/docs/guides/latency-optimization)
