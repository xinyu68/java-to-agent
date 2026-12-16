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
