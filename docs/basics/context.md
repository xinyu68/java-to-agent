# with 与资源管理

文件里有两行文字。程序读完第一行就已经找到了想要的内容。此时函数可以提前返回，可文件是谁关的？如果读取第一行时就出了错，关闭动作还会执行吗？

## 先看最小的资源生命周期

在[文件读写](./files)里，`with` 管理的是磁盘上的文件。这里用标准库 `io` 提供的 `StringIO` 把一段文字放进内存，得到一个能像文本文件一样读取的对象。所有输入都写在代码里。

`with StringIO("甲\n乙") as stream:` 表示进入一段使用文本流的代码，`stream` 是这段代码用来读文字的名字。`readline()` 每次读取一行，`closed` 记录这个对象是否已经关闭。

<<< @/../examples/basics/b16_scope.py#stream [basics/b16_scope.py]

```text
'甲\n'
False
True
```

| 执行到哪里 | 当时发生了什么 |
|---|---|
| 第一条 `print` | 读取“甲”和行尾换行符，`repr` 让 `\n` 可见 |
| 第二条 `print` | 仍在缩进块里，流还开着，原本可以接着读“乙” |
| 第三条 `print` | 缩进退回到 `with` 外面，文本流已经关闭 |

离开 `with` 后，`stream` 这个名字还在，所以仍能查询 `stream.closed`。如果再调用 `stream.readline()`，则会报 `ValueError: I/O operation on closed file`。

这里有两个不同的问题。名字还指向哪个对象，是变量的作用域问题。这个对象还能不能继续读取，是资源的使用期限问题。

## 文件什么时候关掉

先看一个提前返回的函数。`return` 后面是要交给调用方的值，返回字符串和返回流对象，会得到不同的结果。

```python
from io import StringIO


def first_title():
    with StringIO("接口\n检索") as stream:
        return stream.readline().strip()


def get_stream():
    with StringIO("接口\n检索") as stream:
        return stream


print(first_title())
reader = get_stream()
print(reader.closed)
try:
    print(reader.readline())
except ValueError:
    print("流已经关闭")
```

```text
接口
True
流已经关闭
```

第一种写法先读出一行，算出字符串 `"接口"`，接着离开 `with` 并关闭流，最后把字符串交给调用方。这个字符串已经可以独立使用。

第二种写法也会在返回前关闭流。调用方拿到了对象，却失去了继续读取的机会。`except ValueError` 捕获了对已关闭对象进行读取时的异常。

### 读取中途出错

`int("x")` 会抛出 `ValueError`。这次把 [try 和 except](./errors) 放在 `with` 外面，就能观察到错误到达调用方时，流处于什么状态。

```python
from io import StringIO

try:
    with StringIO("x\n7") as stream:
        print("开始读取", stream.closed)
        number = int(stream.readline())
        print(number)
except ValueError:
    print("捕获异常", stream.closed)
```

```text
开始读取 False
捕获异常 True
```

第一行转换失败，`print(number)` 没有执行。程序先退出 `with`，关掉文本流，再进入外层 `except`。如果只在转换之后手写一行 `stream.close()`，异常就可能让程序跳过这一行。

## with 是怎样找到进入和退出动作的

Python 把能配合 `with` 完成进入和退出动作的对象叫作**上下文管理器**。常见的文件对象本身就能做这件事。类似 Java 的 `try-with-resources`，它能把清理放在确定的退出位置。Python 的管理器还可以决定进入时提供什么对象，以及是否处理代码块里发生的异常。

在一个普通[类](./classes)里定义两个特殊方法，就能看清执行过程。

- `__enter__(self)` 在进入代码块时调用。它的返回值会赋给 `as` 后面的名字。
- `__exit__(self, exc_type, exc, tb)` 在成功进入后、离开代码块时调用。后三个参数用来说明有没有异常。先看正常退出时的值。

<<< @/../examples/basics/b16_scope.py#normal [basics/b16_scope.py]

```text
进入
状态 可用
退出 None
结束
```

`Notice()` 创建了管理器，`state` 收到的却是字符串 `"可用"`，因为这是 `__enter__` 返回的值。文件示例里能直接把 `as` 后面的名字当文件读，是因为文件对象在进入时返回了它自己。

正常退出时，`exc_type`、`exc` 和 `tb` 都是 `None`。这里为了观察顺序，退出动作只打印一行。实际关闭文件、释放锁或归还连接，都要由对应的管理器实现。`with` 负责安排调用时机。

### 在 return 和调用方拿到值之间

下面的 `Report` 仍然只用打印来显示进入和收尾时机。这次 `return` 在 `with` 里面，最后一行 `print` 在函数外面。

<<< @/../examples/basics/b16_scope.py#early [basics/b16_scope.py]

```text
开始
即将返回
收尾
调用方拿到 目录
```

“收尾”出现在“调用方拿到”之前。这就是前面 `get_stream()` 会返回已关闭对象的原因。`return`、`break` 等正常离开方式也会触发退出动作。

### 退出时返回 False 和 True 有什么区别

如果有异常从代码块中传出来，`__exit__` 就能拿到更多信息。

| 参数 | 含义 | 本例抛出 `ValueError("编号无效")` 时 |
|---|---|---|
| `exc_type` | 异常的类型 | `ValueError` |
| `exc` | 具体的异常对象 | 打印出来是“编号无效” |
| `tb` | 出错时的调用记录 | 用于定位错误的回溯对象 |

`__exit__` 返回假值时，原异常继续往外传。返回真值时，Python 认为这个管理器已经处理了异常，接着执行 `with` 后面的语句。这种阻止异常继续传播的行为叫作**抑制异常**。

下面用 `suppress` 保存这个选择。代码块用不到进入时返回的对象，所以省略了 `as`。两次都在相同的位置抛出同一个类型的异常。

<<< @/../examples/basics/b16_scope.py#suppress [basics/b16_scope.py]

```text
退出 编号无效
外层捕获
退出 编号无效
继续执行
```

第一次 `flag` 为 `False`，外层收到了错误。第二次为 `True`，直接执行“继续执行”。这两次都没有回到抛错的那一行。

只负责清理的管理器通常返回 `False`，或者省略 `return`，让默认的 `None` 保留异常。没有异常时，退出方法的返回值会被忽略。关闭连接、提交事务、处理错误也分别有自己的约定，不能只凭一行 `with` 推断它们都会发生。

## 用 @contextmanager 定义管理器 {#自己定义一个管理器}

有了[生成器](./generators)和[装饰器](./decorators)，简单的管理器也可以用一个函数表达。标准库 `contextlib` 的 `@contextmanager` 把一个生成器函数包装成能为 `with` 提供管理器的函数。

这里的 `yield` 负责把资源交给 `as` 后面的名字。生成器暂停期间，执行的是外面的 `with` 代码块。离开时，控制权再交回生成器。

<<< @/../examples/basics/b16_context.py [basics/b16_context.py]

```text
第一行
资源已关闭
模拟解析失败 True
```

| 阶段 | 当前执行的部分 | 结果 |
|---|---|---|
| 进入 | `open_notes` 中 `yield` 之前 | 创建文本流 |
| 交出资源 | `yield stream` | `notes` 指向刚创建的文本流 |
| 使用 | `with` 下面的代码 | 打印“第一行”，随后抛出 `ValueError` |
| 退出 | 异常从 `yield` 处重新抛入，执行 `finally` | 关闭流，打印“资源已关闭” |
| 调用方处理 | 外层 `except` | 能看到原来的错误，`notes.closed` 已经是 `True` |

和逐条产生数据的生成器不同，这里正常进入一次只交出一个值。没有到达 `yield` 就正常结束，管理器没有交出资源，会报 `RuntimeError`。正常退出时如果又走到第二个 `yield`，管理器还没有结束，同样会报 `RuntimeError`。

只想记录错误时，还有一个容易忽略的细节。如果在 `yield` 周围捕获了代码块抛出的异常，只打印消息就结束函数，调用方会以为错误已经处理。要让同一个异常继续传出，可以在 `except` 里记录后单独写一行 `raise`。仅仅需要清理时，用这里的 `finally` 就够了。

## 进入时就出错了，谁负责清理 {#自己实现进入和退出协议}

一份文档的第一行应当是字段名 `id`，下一行才是编号。如果希望读取时自动跳过表头，可以在 `__enter__` 中先读一行，确认格式合格，再交出流。

这就出现了新的问题。读表头之前流已经打开，校验失败时，程序还没有成功进入 `with` 代码块。**如果 `__enter__` 自己抛出了异常，Python 不会为这个管理器调用 `__exit__`。**

下面是一份完整实现。先说明其中几处写法。

- `except BaseException:` 能捕获包括中断在内的异常。这里用它来关闭刚刚申请的资源，随后立刻用 `raise` 原样抛出，外层仍然能收到错误。
- `exc_type.__name__` 读取异常类型的名字。`A if 条件 else B` 是条件表达式，条件成立时取 `A`，否则取 `B`。本例只有存在异常类型时才读取它的名字。
- 文件开头三引号里的文字是说明。末尾的[入口判断](./modules)在直接运行文件时依次处理三份输入。

<<< @/../examples/basics/b16_resource.py [basics/b16_resource.py]

```text
7
退出 正常
已关闭 True
退出 ValueError
外层收到错误
已关闭 True
外层收到错误
已关闭 True
```

| 输入 | 能走进 `with` 的缩进块吗 | 谁把流关闭 |
|---|---|---|
| `"id\n7"` | 能，读取数字 7 | `__exit__` 正常退出 |
| `"id\nx"` | 能，整数转换时出错 | `__exit__` 关闭后把错误交给外层 |
| `"bad\n7"` | 不能，第一行就未通过检查 | `__enter__` 的异常分支 |

第三组少了一行“退出”，原因就在最后一列。这里 `manager` 保存管理器本身，`stream` 只在成功进入后才获得已经读过表头的文本流。因此最后用 `manager.buffer.closed` 观察的是本次创建的对象，即使进入失败也能看到它的状态。

如果退出方法选择返回 `True`，第二组的“外层收到错误”会消失。第三组仍然会打印那一行，因为进入时失败，根本没有调用退出方法。

再看一种使用中途的错误。表头为 `id`，数据为 `0` 时，`int(stream.readline())` 能正常得到数字 0。若接着用 1 除以它，就会发生 `ZeroDivisionError`。管理器仍会关闭流，`manager.buffer.closed` 为 `True`。外层只捕获了 `ValueError`，所以除零异常还会继续向外传递。

## 逐行读取时，怎样让文件一直开到需要它的时候

开头的 `get_stream()` 返回得太早。更合适的办法是把 `with` 放到生成器函数内部。每次 `yield` 只交出一行文字，读取暂停时，资源仍处在自己的 `with` 里面。

下面用上一章的 `closing` 管理外层生成器。调用方只要第一行，所以离开外层 `with` 时会主动关闭生成器。

```python
from contextlib import closing
from io import StringIO


def titles(text):
    stream = StringIO(text)
    try:
        with stream:
            for line in stream:
                yield line.strip()
    finally:
        print("文件已关闭", stream.closed)


with closing(titles("接口\n检索")) as rows:
    print("首行", next(rows))
    print("停止读取")
print("已离开外层")
```

```text
首行 接口
停止读取
文件已关闭 True
已离开外层
```

外层的 `closing` 负责调用生成器的 `close()`。生成器从暂停处退出，内层的 `with stream` 负责关闭文本流。`finally` 在这个例子里只观察结果，`stream.closed` 已经为真。这样既没有为了取第一行读完全部内容，也没有把还要继续使用的流提前关掉。

下一章会讲[类型注解与静态检查](./typing)，从函数签名里看出调用方可以传什么、需要处理哪些返回值。

延伸查阅 · [Python 3.12 的 with 语句](https://docs.python.org/zh-cn/3.12/reference/compound_stmts.html#the-with-statement) · [contextmanager](https://docs.python.org/zh-cn/3.12/library/contextlib.html#contextlib.contextmanager) · [内存中的文本流 StringIO](https://docs.python.org/zh-cn/3.12/library/io.html#io.StringIO)
