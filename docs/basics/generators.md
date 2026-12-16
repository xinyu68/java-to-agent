# 迭代器与生成器

有一百份文档，预览页只要前两段。如果提前把所有段落构造成列表，没展示的内容也已经读完。生成器能让调用方决定什么时候再取一项。

## 观察暂停和恢复

<<< @/../examples/basics/b15_generators.py [basics/b15_generators.py]

调用含 `yield` 的函数只创建生成器。第一次 `next` 才进入函数体，执行到 `yield` 把值交给调用者，保留局部变量。下次从上次暂停处继续。先看 Run 面板中“已创建”和“读取”的顺序，最后一次 `list` 得到空列表。

## 可迭代对象和迭代器

列表可以反复调用 `iter(titles)` 得到新的迭代器。生成器自己就是迭代器，已经读完时，再次遍历不会自动从头开始。`for` 内部会处理表示结束的 `StopIteration`，手动获取时可以用 `next(stream, None)` 给出结束值。

在大文件上还需要让**输入**也按需读取。调用 `read_text().splitlines()` 会先把整个文件装进内存。可改成 `with path.open(encoding="utf-8") as f:` 并在其中逐行 `for line in f`。后面的 SSE 端点也会沿用“产生一项、发送一项”的思路。

## 自己动手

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
