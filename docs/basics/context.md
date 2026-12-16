# with 与资源管理

Java 的 try-with-resources 能在正常返回和异常退出时关闭资源。Python 的 `with` 使用进入与退出协议来管理文件、连接、事务等生命周期。

## 先看最小的资源生命周期

```python
from io import StringIO

with StringIO("甲\n乙") as stream:
    print(stream.readline().strip(), stream.closed)

print(stream.closed)
```

```text
甲 False
True
```

`StringIO` 在内存里模拟文本流。第一行打印时还在 `with` 里面，读指针刚越过第一个换行。第二行缩进已经退回去，管理器完成了关闭操作。变量名仍然可用，所以可以查询 `closed`，但不能继续读“乙”。

## 文件什么时候关掉

<<< @/../examples/basics/b16_context.py [basics/b16_context.py]

```text
第一行
资源已关闭
模拟解析失败 True
```

这次让读取逻辑主动抛错。异常离开 `with` 时，控制权先回到 `yield` 所在的位置，`finally` 负责关闭流。等外层 `except` 接手，流早就关闭了。

`with` 会先调用上下文管理器的 `__enter__`，把返回值绑定到 `as` 后的变量。代码块退出时调用 `__exit__`。示例用内存中的 `StringIO` 模拟文本文件，离开后 `stream.closed` 是 `True`，此时再读会抛 `ValueError`。

## 自己定义一个管理器

`@contextmanager` 将生成器函数包装成管理器。`yield` 之前申请资源，交给调用者使用，在 `finally` 里收尾。每次进入必须恰好走到一次 `yield`。如果调用者出现异常，它会在 `yield` 位置重新抛入生成器。

这解释了为什么把 `try/except` 放在错误位置会吞掉调用方的异常。除非你有明确的恢复逻辑，清理后应该允许错误继续传递。数据库会话也遵守同一个原则，关闭连接和提交事务是两个独立动作。

::: details 自测 · 如果 with 里面提前 return，还会执行关闭吗？
只要已经成功进入上下文，普通的 `return` 也会触发退出逻辑。返回已读出的字符串可以继续使用，直接返回这里的 `stream` 则会交给调用者一个已关闭的流。
:::

## 自己动手

运行 `basics/b16_context.py`，依次在抛错、关闭、捕获三行停下。观察两次访问 `closed` 之间发生了什么。

删掉模拟异常，在 `with` 外再检查 `notes.closed`。如果直接返回生成器让别人遍历一个已关闭的文件，会发生什么？

::: details 展开参考解法与验收结果
正常路径此时也应为 `True`。在 `with` 内返回尚未消费的文件迭代器，等调用方真正开始读取时，文件已关闭。将文件的 `with` 放进生成器函数内部，在作用域中逐行 `yield` 即可。
:::

延伸阅读 · [contextlib](https://docs.python.org/zh-cn/3.12/library/contextlib.html#contextlib.contextmanager)
