# 迭代器与生成器

有一百份文档，预览页只要前两段。如果提前把所有段落构造成列表，没展示的内容也已经读完。生成器能让调用方决定什么时候再取一项。

## 观察暂停和恢复

<<< @/../examples/basics/b15_generators.py [basics/b15_generators.py]

```text
已创建
读取 ' 甲 '
甲
读取 ' '
读取 '乙'
乙
读取 '丙'
['丙']
[]
```

**为什么第二次 next 多打印了一次“读取”？** 它会一直执行到下一个 `yield`。空白行清理后是假值，循环直接进入下一轮。两次取值实际读了三行。

| 调用 | 交给调用方的值 | 下一次从哪继续 |
|---|---|---|
| `valid_lines(...)` | 生成器对象 | 函数第一行 |
| 第一次 `next` | `"甲"` | 第一次 `yield` 之后 |
| 第二次 `next` | `"乙"` | 读取“丙”前 |
| 第一次 `list` | `["丙"]` | 已结束 |
| 第二次 `list` | `[]` | 仍然结束 |

调用含 `yield` 的函数只创建生成器。第一次 `next` 才进入函数体，执行到 `yield` 把值交给调用者，保留局部变量。下次从上次暂停处继续。这里的生成器保存了循环位置和当前的 `raw`，不用从头扫描前三行。

## 可迭代对象和迭代器

列表可以反复调用 `iter(titles)` 得到新的迭代器。生成器自己就是迭代器，已经读完时，再次遍历不会自动从头开始。`for` 内部会处理表示结束的 `StopIteration`，手动获取时可以用 `next(stream, None)` 给出结束值。

在大文件上还需要让**输入**也按需读取。调用 `read_text().splitlines()` 会先把整个文件装进内存。可改成 `with path.open(encoding="utf-8") as f:` 并在其中逐行 `for line in f`。后面的 SSE 端点也会沿用“产生一项、发送一项”的思路。

## 流式接收时，停止读取等于结束了吗

假设界面只显示第一段就取消。下面用本地片段模拟一条流，打印代替实际连接与释放。`getgeneratorstate` 用于看生成器正处在哪个阶段。

<<< @/../examples/basics/b15_streams.py [basics/b15_streams.py]

```text
GEN_CREATED
连接
读取 检
显示 检
GEN_SUSPENDED
断开
GEN_CLOSED
结束
```

第一行验证了惰性求值。调用 `stream()` 时尚未执行“连接”。循环请求第一项后才开始读取。`yield` 暂停时，局部变量和待执行的 `finally` 都还在。`break` 只退出消费端的循环，`parts` 仍然引用这个暂停的生成器。如果此时调用 `next(parts)`，还会继续读到“索”。

`parts.close()` 在暂停处让生成器收到 `GeneratorExit`，触发清理并结束。之后 `next(parts, "结束")` 给出结束标记。若正常遍历到结尾，`finally` 也会执行。一个从未启动的生成器还没有进入函数体，直接关闭它不会打印“连接”或“断开”。

## 让提前退出也能清理

在 PyCharm 中，把 `b15_streams.py` 的主程序替换成下方代码。`closing` 在离开 `with` 时对持有的对象调用 `close()`，下一章会解释这种协议。

```python
from contextlib import closing

with closing(stream()) as parts:
    print("首段", next(parts))
print(getgeneratorstate(parts))
```

```text
连接
读取 检
首段 检
断开
GEN_CLOSED
```

这里控制的是同步生成器的生命周期。后续接模型流时，底层客户端还要按其文档释放连接或取消请求。只停止往界面写入，无法证明上游已停止工作。

::: details 自测 · 将生成器改为 return list(...)，为什么失去首段优势？
`list` 在返回前消费全部元素，最后一个元素迟迟不到时，第一段也无法交付。如果只要预览，消费端应限制读取量并确保释放上游资源。可删掉示例中的 `break` 做对照，正常读完时，“断开”出现在循环结束前，状态已是 `GEN_CLOSED`。
:::

[生成器迭代器的 close 方法](https://docs.python.org/zh-cn/3.12/reference/expressions.html#generator.close)

::: details 自测 · 第一次 next 后就调用 list(stream)，会包含“甲”吗？
不会。已经交出去的值不会被重新收集，结果是 `["乙", "丙"]`。要从头读取，应从原始数据重新创建生成器。
:::

## 自己动手

在 `basics/b15_generators.py` 中把断点设在 `yield`，按 Resume 观察每次返回的 `raw`。做下面的练习时重新创建流。

只取前两条非空行，要求看不到“读取 '丙'”的日志。

::: details 展开参考解法与验收结果
```python
from itertools import islice

stream = valid_lines([" 甲 ", " ", "乙", "丙"])
print(list(islice(stream, 2)))
```

结果为 `['甲', '乙']`。执行 `list(stream)[:2]` 虽然值相同，却会提前消费“丙”。
:::

延伸阅读 · [生成器](https://docs.python.org/zh-cn/3.12/tutorial/classes.html#generators)
