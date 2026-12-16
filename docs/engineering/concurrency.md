# 线程、进程与 GIL

等十个文档下载和给十段纯 Python 代码做密集计算，瓶颈可能完全不同。先判断程序是在等外部资源，还是在占用 CPU。

## 线程如何重叠等待

<<< @/../examples/engineering/e09_concurrency.py [engineering/e09_concurrency.py]

`sleep` 模拟 I/O 等待。在四个线程中同时执行四次短等待，总时长通常比顺序运行短。`pool.map` 按输入次序交付结果，一个较慢的首项可能推迟后面结果的展示。若要谁先好先处理，用 `submit` 配合 `as_completed`。

## 和 Java 线程池有什么区别

本课程使用常规 CPython 3.12。同一解释器中的线程执行 Python 字节码受到 GIL 约束，阻塞 I/O 时通常能释放它。纯 Python 的重计算往往更适合使用进程池。调用会释放 GIL 的原生库时要以测量为准。共享可变数据的复合操作仍然需要同步。

进程有各自的地址空间，跨进程参数和结果需要传输。Windows 上工作进程会导入主模块，所以进程池的创建要放进 `if __name__ == "__main__":`，工作函数要放在模块顶层。短任务常常抵不过创建进程的成本。

## 自己动手

将线程数改成 1 和 2 各运行一次。每轮等待 30 毫秒时，大约需要几轮？

::: details 展开参考解法与验收结果
四个任务分别需要 4 轮和 2 轮，结果顺序相同。真实耗时会受调度影响，验证时别把精确毫秒数硬编码进测试。并发上限也要考虑下游容量。
:::

延伸阅读 · [concurrent.futures](https://docs.python.org/zh-cn/3.12/library/concurrent.futures.html)
