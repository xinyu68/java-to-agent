# with 与资源管理

Java 的 try-with-resources 能在正常返回和异常退出时关闭资源。Python 的 `with` 使用进入与退出协议来管理文件、连接、事务等生命周期。

## 文件什么时候关掉

<<< @/../examples/basics/b16_context.py [basics/b16_context.py]

`with` 会先调用上下文管理器的 `__enter__`，把返回值绑定到 `as` 后的变量。代码块退出时调用 `__exit__`。示例用内存中的 `StringIO` 模拟文本文件，离开后 `stream.closed` 是 `True`，此时再读会抛 `ValueError`。

## 自己定义一个管理器

`@contextmanager` 将生成器函数包装成管理器。`yield` 之前申请资源，交给调用者使用，在 `finally` 里收尾。每次进入必须恰好走到一次 `yield`。如果调用者出现异常，它会在 `yield` 位置重新抛入生成器。

这解释了为什么把 `try/except` 放在错误位置会吞掉调用方的异常。除非你有明确的恢复逻辑，清理后应该允许错误继续传递。数据库会话也遵守同一个原则，关闭连接和提交事务是两个独立动作。

## 自己动手

删掉模拟异常，在 `with` 外再检查 `notes.closed`。如果直接返回生成器让别人遍历一个已关闭的文件，会发生什么？

::: details 展开参考解法与验收结果
正常路径此时也应为 `True`。在 `with` 内返回尚未消费的文件迭代器，等调用方真正开始读取时，文件已关闭。将文件的 `with` 放进生成器函数内部，在作用域中逐行 `yield` 即可。
:::

延伸阅读 · [contextlib](https://docs.python.org/zh-cn/3.12/library/contextlib.html#contextlib.contextmanager)
