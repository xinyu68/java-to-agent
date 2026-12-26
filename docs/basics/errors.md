# 异常处理与定位

一张表里有三个文档编号，依次是 `"5"`、`"x"`、`"8"`。第一个能转成整数，第二个转不了。第三个还有机会被读到吗？

答案取决于程序在哪里处理错误。先单独看中间这个 `"x"`。

## 怎么读 traceback

`int("5")` 得到整数 `5`。`int("x")` 的写法符合语法，但运行时发现 `"x"` 无法转换为整数。Python 会报告一个 **异常**，用异常的类型表示出了哪一类问题，用消息说明细节。

下面的 `read_id.py` 故意保留了这个错误。程序执行到转换处就会中断，控制台会显示一段调用记录，叫作 **回溯**（traceback）。这里是 Python 3.12 的实际输出，文件路径只保留了文件名。

```python [read_id.py]
def read_id(raw):
    return int(raw)


print(read_id("x"))
print("处理完成")
```

```text
Traceback (most recent call last):
  File "read_id.py", line 5, in <module>
    print(read_id("x"))
          ^^^^^^^^^^^^
  File "read_id.py", line 2, in read_id
    return int(raw)
           ^^^^^^^^
ValueError: invalid literal for int() with base 10: 'x'
```

一大段英文里，最有用的是三条线索。从下往上读就能把它们串起来。

| 从哪里看 | 在这份输出里读到了什么 |
|---|---|
| 最后一行 | `ValueError` 表示值有问题。`base 10` 是十进制，末尾的 `'x'` 是转换失败的输入 |
| 离异常最近的 `File` | `line 2, in read_id` 表示失败发生在函数内的第 2 行，尖号指向 `int(raw)` |
| 再上一个 `File` | `line 5, in <module>` 表示文件顶层的第 5 行调用了这个函数，传入的正是 `"x"` |

这两处行号都指 **Python 源码**。程序从第 5 行进入第 2 行，转换失败，函数没能返回一个编号。外面的 `print` 也就没有值可显示。错误一路传回调用处，始终没有代码处理它，最后一句“处理完成”也没有执行。

如果是在 PyCharm 里看到这段输出，点击 `File` 后的文件和行号通常能直接跳到相应的代码。不同运行方式显示的路径和尖号可能略有差别。

## try 和 except，转换失败后从哪一行继续

`try:` 下面缩进的代码是正常情况下要执行的操作。`except ValueError:` 表示其中一旦出现 `ValueError`，就转去执行这个分支。这叫作**捕获异常**，作用类似 Java 的 `catch`。

<<< @/../examples/basics/b11_handling.py#catch [basics/b11_handling.py]

```text
编号应为整数
处理完成
```

`int("x")` 失败时，赋值没有完成。Python 跳过了 `try` 里余下的 `print("编号", value)`，转去打印“编号应为整数”。最后一行和 `try` 左侧对齐，它位于整段处理逻辑之外，因此还会执行。

捕获错误后，程序从**整个处理块的后面**继续。失败的那一行不会自动重试。

## ValueError 和 TypeError 有什么区别

`"x"` 是字符串，`int` 接受这种类型，只是里面的内容不合适。`None` 表示没有值，`int(None)` 连参数类型都不接受。要分别说明原因，可以在同一个 `try` 后面写多个 `except`。

下面还有两处新写法。

- `except ValueError as error:` 把这次异常对象暂时命名为 `error`。在分支里用 `print(error)` 可以看到原始消息。
- `else:` 放在所有 `except` 后面，`try` 这次正常走到末尾才会执行。这里把需要转换结果的代码放进 `else`。

<<< @/../examples/basics/b11_handling.py#types [basics/b11_handling.py]

```text
格式错误 invalid literal for int() with base 10: 'x'
类型错误
编号 8
```

| 输入 | `int` 这一步 | 进入的分支 |
|---|---|---|
| `"x"` | 类型可接受，内容无法解析 | `except ValueError` |
| `None` | 参数类型不合适 | `except TypeError` |
| `"8"` | 得到整数 `8` | `else` |

发生异常时，Python 按顺序找第一个匹配的 `except`，只执行这一个。一个都匹配不上，异常会继续传给外层代码。若上面只写了 `except ValueError`，程序就会停在 `None` 这一项。

`else` 还有一个好处。`try` 里面只有转换操作，后续处理在 `else` 里即使也抛出 `ValueError`，这里的 `except` 也不会把它误报成编号格式错误。

::: details 从前几章遇到的错误查原因
| 报错 | 一个典型写法 | 先看哪里 |
|---|---|---|
| `IndexError` | `"AB"[2]` | 两个字符的下标是 0 和 1 |
| `KeyError` | `{"id": 7}["title"]` | 字典里只有 `id` 这个键 |
| `ValueError` | `int("")` | 空字符串里没有数字 |
| `TypeError` | `"7" + 1` | 加号两边分别是字符串和整数 |
| `NameError` | `print(totle)`，只定义过 `total` | 名字是否拼错，执行到这里时有没有定义过 |

如果看到 `SyntaxError`，例如 `if` 条件后少了冒号，Python 在准备执行这个文件时就发现语法不合法，文件里的 `try` 也还没有机会运行。
:::

## finally，成功和失败都要做的事

每条编号处理完都要显示一句“本条结束”。把它分别写进 `except` 和 `else` 会重复，放进 `finally` 只要写一次。

<<< @/../examples/basics/b11_handling.py#cleanup [basics/b11_handling.py]

```text
编号 5
本条结束
转换失败
本条结束
```

处理 `"5"` 时先走 `else`，再走 `finally`。处理 `"x"` 时先走 `except`，再走 `finally`。这两条输入都会继续，所以这里把最后一句放在整段代码外面也能得到相同的输出。

差别在于**提前离开**。如果异常没有被捕获，或者函数执行到 `return` 要返回，Python 仍会先执行 `finally`，而处理块后面的普通语句可能根本走不到。因此 `finally` 适合做清理工作。在 `finally` 里写 `return` 会覆盖原来的返回结果，还可能让正在传播的异常消失。

## try 放在循环里面还是外面

回到开头的三个编号。第一种写法用 `try` 包住整个循环。`ids.append(int(raw))` 先转换，成功后才会把结果追加到列表。

<<< @/../examples/basics/b11_handling.py#stop [basics/b11_handling.py]

```text
遇到错误
[5]
```

处理 `"x"` 时，程序为了进入 `except` 已经离开了整个 `for` 循环。处理完错误，下一行就是 `print(ids)`。第三个编号没有被读取。

第二种写法让每轮循环各自处理一次转换。

<<< @/../examples/basics/b11_handling.py#skip [basics/b11_handling.py]

```text
遇到错误
[5, 8]
```

这次 `except` 仍在循环里面。它打印完“遇到错误”，这一轮就结束了，`for` 自然会继续取 `"8"`。这里甚至不需要额外写 `continue`。

需要保留合格记录时，按行处理更方便。如果规则要求一处出错就停止读取，可以在循环外处理。**停止读取也不会自动撤销已做的操作**，第一种写法里的 `5` 就还在列表中。

## raise，主动说明哪条规则没通过

`int("0")` 能成功得到整数 `0`。但假设文档编号必须从 1 开始，转换成功后还需要再判断一次。

`ValueError("编号必须为正数")` 创建带有说明的异常对象。前面加上 `raise` 才会抛出这个异常，类似于 Java 的 `throw`。函数当前这条执行路径就停在这里，调用它的地方可以用 `except` 处理。

<<< @/../examples/basics/b11_handling.py#positive [basics/b11_handling.py]

```text
编号必须为正数
编号 8
```

传入 `0` 时，函数执行 `raise`，没有走到 `return`。传入 `8` 时，`8 < 1` 为 `False`，函数跳过 `raise`，执行 `return value`。外层 `else` 这才有编号可打印。

[文档索引](./collections#index)里遇到重复编号也是同一类选择。可以直接记下错误后跳过这一条，也可以由检查编号的函数抛出异常，让调用方决定是否继续导入。

## 在边界翻译错误

`int` 知道 `"x"` 转换不了，却不知道这是第几行文档。读取单行的函数知道行号，最外层循环知道整批数据能不能跳过坏行。把这三件事分开，错误提示就能从“转换失败”变成“第 2 行不是整数”。

接下来用一种自定义异常 `InvalidRow` 表示“这一行不合格”。

- `class InvalidRow(ValueError):` 表示它继承自 `ValueError`。`pass` 是占位语句，类已经有了自己的名字，暂时直接沿用父类的行为。
- `raise InvalidRow(...) from exc` 抛出带行号的新异常，同时把捕获到的原异常 `exc` 记为直接原因。
- 函数名后面的 `raw: str`、`line: int` 和 `-> int` 是[类型注解](./typing)，说明期望接收字符串和整数、返回整数。它们不会自动转换输入。`enumerate(..., 1)` 从 1 开始给原始数据编号。

<<< @/../examples/basics/b11_errors.py [basics/b11_errors.py]

```text
第 2 行不是整数
第 3 行必须为正数
[5, 8]
```

| 数据行 | 转换过程 | `read_id` 交给外层的结果 |
|---|---|---|
| 1 | `"5"` 转成 `5` | 返回 `5`，追加到列表 |
| 2 | `"x"` 转换时抛出 `ValueError` | 捕获后抛出 `InvalidRow`，保留转换失败的原因 |
| 3 | `"0"` 转成 `0` | 正数检查主动抛出 `InvalidRow`，没有更早的转换异常 |
| 4 | `"8"` 转成 `8` | 返回 `8`，追加到列表 |

外层只处理 `InvalidRow`。如果内部调用意外传入 `None`，`int(None)` 抛出的 `TypeError` 会继续传出去，提醒维护者检查调用过程。若数据规范本来就允许空值，则可以在转换前用 `raw is None` 单独处理。

::: details 为什么有时日志里连续出现两段回溯？
上面的程序在外层捕获了 `InvalidRow`，所以只打印它的消息。如果第 2 行的异常一直传到程序顶层，控制台会把前后两次异常连起来。以下节选保留了中间的提示和首尾两条异常消息。

```text
ValueError: invalid literal for int() with base 10: 'x'

The above exception was the direct cause of the following exception:

InvalidRow: 第 2 行不是整数
```

先看最后一行，知道哪条数据无法导入。再向上找到 `direct cause`，就能知道底层失败的具体原因。

| 在 `except` 中的写法 | 效果 |
|---|---|
| 单独写 `raise` | 继续抛出当前异常，保留回溯 |
| `raise InvalidRow(...) from exc` | 抛出新异常，把直接原因保存在新异常的 `__cause__` 属性中 |
| `raise InvalidRow(...) from None` | 在默认回溯中隐藏之前的异常信息 |

在处理一个异常时又抛出另一个异常，Python 还会把先前异常记录为上下文 `__context__`。`from None` 控制的是默认展示，先前的上下文仍可能存在。面向外部用户时，可以单独返回允许展示的错误字段，原始输入和回溯留在内部排查。
:::

## 让错误既能被人读，也能被程序统计

导入报告还想知道有多少条格式错误、多少条编号不为正数。如果通过查找提示中的“不是整数”来计数，提示一改，统计就会失效。

下面给异常对象增加两个属性，`line` 存原始数据行号，`code` 存稳定的错误代码。`BAD_ID` 代表编号格式不对，`NOT_POSITIVE` 代表编号不为正数。`super().__init__(...)` 调用父类的初始化方法，把打印异常时要显示的消息交给它。

计数沿用[字典累加](./dicts)的写法。`type(cause).__name__` 取得原因的类型名称，例如 `"ValueError"`。`counts.values()` 给出各类错误的次数，内置函数 `sum` 把这些次数相加。每次调用 `collect` 都重新建立列表和字典，两批结果各算各的。

<<< @/../examples/basics/b11_handling.py#summary [basics/b11_handling.py]

```text
第 2 行，NOT_POSITIVE 无直接原因
第 3 行，BAD_ID ValueError
[4, 6]
{'NOT_POSITIVE': 1, 'BAD_ID': 1}
失败总数 2
第 2 行，BAD_ID ValueError
第 3 行，NOT_POSITIVE 无直接原因
第 5 行，BAD_ID ValueError
[5, 8, 9]
{'BAD_ID': 2, 'NOT_POSITIVE': 1}
失败总数 3
```

第一批的 `"-1"` 是合法的整数文本，程序主动拒绝了它。“无直接原因”指没有底层异常，拒绝理由已经记在 `NOT_POSITIVE` 里。下一行的 `"x"` 连转换都没通过，所以能追到原来的 `ValueError`。

第二批多了两个容易混淆的输入。空字符串 `""` 没有数字，和 `"x"` 一起记入 `BAD_ID`。`" 9 "` 两端有空格，`int` 仍能正常读出 `9`。因此成功三个，失败三个。

::: details 数据的第 2 行和源码的第 10 行，怎样分别定位？
异常对象的 `__traceback__` 保存了回溯。标准库模块 `traceback` 提供 `extract_tb`，能把回溯展开为一组调用记录，每条记录叫一个栈帧。`frames[-1]` 取最后一条，`lineno` 是源码行号，`name` 是函数名，`line` 是这行源码。

下面只保留一次失败。以这段代码单独保存的 Python 文件为准，第一行是 `import traceback`，空行也计入行号。读出源码需要运行时能访问这个文件。

```python
import traceback


class RowError(ValueError):
    pass


def parse(raw):
    try:
        return int(raw)
    except ValueError as cause:
        raise RowError("编号格式错误") from cause


try:
    parse("x")
except RowError as error:
    cause = error.__cause__
    if cause is not None:
        frames = traceback.extract_tb(cause.__traceback__)
        frame = frames[-1]
        print(frame.lineno, frame.name)
        print(frame.line)
```

```text
10 parse
return int(raw)
```

第 10 行是最初发生转换错误的地方。这里取的是 `cause.__traceback__`。如果查看外层 `error.__traceback__` 的最后一条记录，得到的会是第 12 行的 `raise RowError(...)`。前面的 `error.line` 是我们自己记录的输入行号，和这里栈帧上的源码完全独立。
:::

下一章的[文件读写、with 与路径](./files)会把输入换成文件。找不到文件、文件内容读不出来、读出的编号不合格，出错的位置不同，程序能做的处理也不同。

延伸查阅 · [Python 3.12 错误和异常](https://docs.python.org/zh-cn/3.12/tutorial/errors.html) · [异常上下文](https://docs.python.org/zh-cn/3.12/library/exceptions.html#exception-context) · [回溯与栈帧](https://docs.python.org/zh-cn/3.12/library/traceback.html#traceback.extract_tb)
