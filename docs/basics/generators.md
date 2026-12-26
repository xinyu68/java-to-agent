# 迭代器与生成器

文档有一百段，预览区只显示前两段。如果拿到第一段就可以显示，为什么还要等后面的内容全部读完？Python 的 `for` 循环本来就有“一次拿一项”的能力。先从一个只有两个标题的列表看起。

## 可迭代对象和迭代器

`for` 能从一份列表里按顺序取出标题，每次取到一个就执行一次循环体。像列表、字符串这样可以交给 `for` 遍历的对象，叫作**可迭代对象**。

<<< @/../examples/basics/b15_iteration.py#turn [basics/b15_iteration.py]

```text
接口
检索
```

两轮循环用的是同一个列表。第一次取到“接口”，第二次为什么知道该取“检索”了？

### iter 记住位置，next 取出下一项

Python 内置的 `iter(titles)` 可以从列表得到一个**迭代器**。迭代器负责记住这次遍历走到了哪里。`next(items)` 向它要下一项，成功取到后，位置就会往前移。

`next` 还能多接收一个参数，表示取不到下一项时交回什么值。这里用“读完了”作为结束标记。

<<< @/../examples/basics/b15_iteration.py#cursor [basics/b15_iteration.py]

```text
接口
检索
读完了
['接口', '检索']
```

| 执行到哪里 | 这次拿到什么 | 下一次能拿到什么 |
|---|---|---|
| `items = iter(titles)` | 一个迭代器 | 接口 |
| 第一次 `next(items)` | 接口 | 检索 |
| 第二次 `next(items)` | 检索 | 没有下一项了 |
| `next(items, "读完了")` | 读完了 | 仍然没有下一项 |

最后打印原列表时，两个标题都还在。变化的是迭代器的位置。Java 的 `Iterable` 和 `Iterator` 也有类似的分工。

### 不提供结束标记会怎样

如果没有下一项，直接调用 `next(items)` 会抛出 `StopIteration`。这是表示迭代结束的异常。`for` 会处理它，所以前面正常遍历列表时看不到报错。

把第一段 `for` 的取值过程用普通循环展开，就可以看到结束的位置。这里的 `while True` 表示持续循环，遇到 `break` 才退出。

<<< @/../examples/basics/b15_iteration.py#stop [basics/b15_iteration.py]

```text
接口
检索
读完了
```

第三次取值时没有给 `title` 赋新值，程序直接进入 `except StopIteration`，然后退出循环。之后的 `print("读完了")` 才执行。`try` 里只放取值这一步，便于区分“数据已读完”和处理数据时的其他问题。

只关心下一项时，`next(items, None)` 也很常见。如果数据本身允许出现 `None`，就无法从这个返回值判断是否结束。这时用 `for` 遍历，或者单独捕获 `StopIteration`，都能保留原来的含义。

### 为什么第二次 list 得到空列表

`list(items)` 会一直取到迭代结束，把这次取到的所有值放进一个新列表。

<<< @/../examples/basics/b15_iteration.py#reuse [basics/b15_iteration.py]

```text
接口
['检索', '部署']
[]
['接口', '检索', '部署']
```

“接口”已经由第一行 `next` 取走了。第一次 `list(items)` 收到剩下两个，第二次自然只剩空列表。最后一行把原列表 `titles` 交给 `list`，可以从头遍历，所以三个标题又都出现了。

对列表调用 `iter(titles)` 能得到新的迭代器。对迭代器本身调用 `iter(items)`，得到的还是它自己，读到的位置不会复原。

## 观察暂停和恢复

如果内容还需要一页一页地生成，怎样等到调用方需要下一页时才接着做？

普通函数里的 [return](./functions) 会结束这次调用。这里换一个关键字 **`yield`**，它会交出一个值，暂停在这里，并保留下一次继续执行所需的状态。包含 `yield` 的这种函数叫作**生成器函数**。

调用 `pages()` 会得到一个生成器对象。生成器也是迭代器，所以可以使用刚才的 `next`。

<<< @/../examples/basics/b15_iteration.py#pause [basics/b15_iteration.py]

```text
已经创建
准备第一页
甲
准备第二页
乙
两页都已交出
没有下一页
```

| 调用方执行的代码 | 函数里执行到哪里 | 调用方得到什么 |
|---|---|---|
| `book = pages()` | 函数体还没开始 | 一个生成器对象 |
| 第一次 `next(book)` | 打印“准备第一页”，停在第一个 `yield` | 甲 |
| 第二次 `next(book)` | 从第一个 `yield` 后面继续，停在第二个 `yield` | 乙 |
| 第三次 `next(book, "没有下一页")` | 打印“两页都已交出”，函数结束 | 指定的结束标记 |

最容易漏掉的是最后一步。第二次取到“乙”时，函数还停在 `yield "乙"`。只有继续索取下一项，正常执行才会走到最后一句 `print`。生成器也可以用 `return` 提前结束，调用方的 `for` 到此就会停下。

## 取两条有效内容，为什么读了三行

现在把 `yield` 放到循环里。输入有四行，第二行只有一个空格。`raw.strip()` 去掉两端空白，清理后的空字符串不能通过 `if`，因此不会交给外层。日志里的 `repr(raw)` 把引号也显示出来，方便看清空格。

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

第一次 `next(stream)` 读一行就返回“甲”。第二次先读到空格，跳过 `yield`，继续读到“乙”才暂停。因此**一次取值可能处理多行原始数据**。生成器保留了循环位置和局部变量，后面只剩“丙”可以交出。

此处如果在取到“甲”后立刻收集剩余值，结果是 `['乙', '丙']`。等到已经取走“乙”才收集，就像输出里那样只得到 `['丙']`。

### 怎样只读到第二条有效内容

标准库 `itertools` 中的 `islice(source, 2)` 能创建一个最多从开头取两项的迭代器。这里的 `source` 是已经过滤空白行的生成器。最终的 `list` 只收集 `islice` 提供的内容。

下面两次都从同样的四行输入开始，各自创建一个新的生成器。

```python
from itertools import islice


def valid_lines(lines):
    for raw in lines:
        print("读取", repr(raw))
        title = raw.strip()
        if title:
            yield title


rows = [" 甲 ", " ", "乙", "丙"]
print("先限制条数")
print(list(islice(valid_lines(rows), 2)))
print("先全部收集")
print(list(valid_lines(rows))[:2])
```

```text
先限制条数
读取 ' 甲 '
读取 ' '
读取 '乙'
['甲', '乙']
先全部收集
读取 ' 甲 '
读取 ' '
读取 '乙'
读取 '丙'
['甲', '乙']
```

返回的两个标题相同，日志却差了一行。第二种写法先把全部结果放进列表，切片发生在读取“丙”之后。处理大文件时，这个差别会影响读取量和等待时间。

还要看输入从哪里来。`read_text().splitlines()` 在进入生成器之前就已经把整个文件读进内存了。如果源数据来自[文本文件](./files)，在 `with` 里面直接用 `for line in file`，就可以一行一行处理。把结果全部转成列表仍会占用保存全部结果的空间。

### 一行能写完时，生成器表达式怎么读

前面学过[列表推导式](./comprehensions)。用方括号会立即构造列表。把表达式放在圆括号里，得到的是**生成器表达式**。这里按需去掉空白，保留有内容的标题。

<<< @/../examples/basics/b15_iteration.py#expression [basics/b15_iteration.py]

```text
甲
['乙']
[]
```

从 `for s in rows` 开始读，每次取一行。`if s.strip()` 负责过滤，最左边的 `s.strip()` 决定交出什么。非空行会执行两次 `strip`。清理过程比较复杂或需要记录日志时，前面的 `def` 和 `yield` 可以让过滤和输出共用同一个中间结果。

## 流式接收时，停止读取等于结束了吗

界面只显示第一段就不再继续。`break` 能让外面的 `for` 停下，此时生成器里面的 [finally](./errors) 什么时候执行？

这里的 `parts.close()` 表示主动关闭生成器。它会让已经暂停的生成器在暂停处收到一个叫作 `GeneratorExit` 的退出信号。下面的 `finally` 负责在退出时打印“清理”。

<<< @/../examples/basics/b15_iteration.py#early [basics/b15_iteration.py]

```text
显示 检
循环已结束
仍能读到 索
清理
没有下一段
```

`break` 之后，变量 `parts` 还指着暂停的生成器，所以 `next(parts)` 能接着拿到“索”。这时它又暂停了。直到 `parts.close()` 才执行清理，之后取值只得到结束标记。

同样的行为也适用于前面过滤空白行的 `valid_lines`。输入 `["", "A", "", "B"]` 时，第一次 `next` 只读前两行，拿到 `"A"`。此时关闭生成器，再调用 `next(stream, "结束")` 会得到 `"结束"`，第三行的空字符串和最后的 `"B"` 都不会被读取。

::: details 查看生成器状态，区分创建、暂停和关闭
标准库 `inspect` 里的 `getgeneratorstate` 可以查询生成器的状态。下面用本地文字模拟逐段返回的内容，用打印表示连接和断开，没有实际网络请求。文件开头三引号包住的是说明文字。末尾的[入口判断](./modules)让演示在直接运行文件时执行。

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

| 状态 | 例子里发生了什么 |
|---|---|
| `GEN_CREATED` | 生成器刚创建，还没有打印“连接” |
| `GEN_SUSPENDED` | 已交出“检”，外面的循环退出，生成器仍停在 `yield` |
| `GEN_CLOSED` | 主动关闭，执行过 `finally`，不能继续读取 |

如果正常遍历到末尾，`finally` 也会执行。还没开始读取就关闭时，函数体根本没有执行，这个例子也就不会打印“连接”或“断开”。
:::

## 让提前退出也能清理

如果外层显示内容时也可能出错，只在最后一行手动调用 `close()`，就可能执行不到那一行。标准库 `contextlib` 提供的 `closing` 可以把有 `close()` 方法的对象交给 `with` 管理。`as parts` 让缩进块里的代码拿到这个对象，离开时会自动调用它的 `close()`。

```python
from contextlib import closing


def stream():
    print("连接")
    try:
        for piece in ["检", "索"]:
            print("读取", piece)
            yield piece
    finally:
        print("断开")


with closing(stream()) as parts:
    print("首段", next(parts))
print("离开显示区")
```

```text
连接
读取 检
首段 检
断开
离开显示区
```

这次只读了第一段。离开 `with` 时先关闭生成器，打印“断开”，然后才打印“离开显示区”。

这个例子能保证本地同步生成器执行自己的清理逻辑。真正接收大模型的流式响应时，服务是否停止生成，还要看客户端如何取消请求、关闭底层连接，以及服务端怎样处理断开。仅凭界面不再显示新文字，无法判断上游是否已经停止。

下一章会从一个能读两行文字的文件出发，解释 [with 怎样管理资源](./context)，以及代码块里发生异常时谁负责关闭。

延伸查阅 · [Python 3.12 迭代器与生成器](https://docs.python.org/zh-cn/3.12/tutorial/classes.html#iterators) · [islice](https://docs.python.org/zh-cn/3.12/library/itertools.html#itertools.islice) · [生成器的 close 方法](https://docs.python.org/zh-cn/3.12/reference/expressions.html#generator.close) · [closing](https://docs.python.org/zh-cn/3.12/library/contextlib.html#contextlib.closing)
