# 异常处理与定位

把一批文本转换成文档编号。遇到坏行要告诉维护者哪一行错了，还要让其他行继续。决定在哪一层捕获异常，取决于哪一层知道如何恢复。

## 在边界翻译错误

<<< @/../examples/basics/b11_errors.py [basics/b11_errors.py]

```text
第 2 行不是整数
第 3 行必须为正数
[5, 8]
```

`"x"` 无法执行整数转换，所以第二行异常带着来自 `int` 的原始原因。`"0"` 可以转换成 0，第三行是在正数校验时主动抛错。两者在外层都由 `except InvalidRow` 接住。只有第 1、4 行正常走到 `else`。

内层函数只认识一条输入。`int("x")` 抛出 `ValueError`，我们用 `raise ... from exc` 增加行号，并把原始异常保存在 `__cause__`。外层知道这是批处理，于是收集错误并继续。正数检查属于业务规则，转换成功也要检查。

## 怎么读 traceback

如果让第二行的错误继续向外传播，堆栈中会出现这样的因果链。这里只摘录异常信息。

```text
ValueError: invalid literal for int() with base 10: 'x'

The above exception was the direct cause of the following exception:

InvalidRow: 第 2 行不是整数
```

先读最下方的异常类型和消息，定位到第 2 行数据。向上找 `direct cause`，可以确认原始输入是 `'x'`，失败在整数转换。再沿堆栈找自己写的 `read_id`，就知道应该在哪一层决定跳过还是拒绝整批数据。

- `try` 里只放预期可能失败的步骤，减少误捕获。
- `else` 只在该段正常执行时运行，适合追加成功数据。
- `finally` 常用来释放资源。文件和连接优先考虑支持上下文协议的管理器。
- 捕获不了解的错误后静默返回空列表，会把“系统故障”混同为“没有记录”。

## 让错误既能被人读，也能被程序统计

假设导入任务需要按错误原因计数。靠拆分提示文案来判断类型，很容易被一次翻译或改字破坏。可以给异常对象增加结构化字段，再从 traceback 里取出具体失败位置。

```python
import traceback


class RowError(ValueError):
    def __init__(self, line, code):
        self.line = line
        self.code = code
        super().__init__(f"第 {line} 行，{code}")


def parse(raw, line):
    try:
        return int(raw)
    except ValueError as cause:
        raise RowError(line, "BAD_ID") from cause


try:
    parse("x", 2)
except RowError as error:
    print(error.line, error.code)
    cause = error.__cause__
    if cause is not None:
        frame = traceback.extract_tb(cause.__traceback__)[-1]
        print(type(cause).__name__, frame.name, frame.line)
```

在 PyCharm 把代码保存为普通 Python 文件运行，源码可读时输出如下。

```text
2 BAD_ID
ValueError parse return int(raw)
```

`super().__init__` 把可读消息交给异常基类。`error.line` 指输入文件的第 2 行，`frame.lineno` 指 Python 源文件中的代码行号。`extract_tb` 按调用顺序列出栈帧，末项定位最内层的 Python 调用。这里选择 `cause` 的 traceback，才能定位 `int` 转换。换成 `error` 自己的 traceback 末项，看到的将是包装错误的 `raise RowError(...)`。

| 在 except 里写 | 作用 |
|---|---|
| `raise` | 保留当前异常继续向上传递 |
| `raise RowError(...) from cause` | 创建业务异常，显式记录直接原因 |
| `raise RowError(...) from None` | 标准 traceback 隐藏先前上下文，排错信息减少 |

在处理一个异常时抛出另一个异常，Python 会保留隐式上下文 `__context__`。`from None` 控制展示，仍可能保留这个上下文。对外接口需要独立构造可公开的错误字段，避免直接返回原始异常、堆栈和用户输入。

::: details 自测 · 把 parse("x", 2) 换成 parse(None, 2)，会输出 BAD_ID 吗？
不会。`int(None)` 抛 `TypeError`，此处只把 `ValueError` 翻译成业务错误。若导入规范允许空列，应先为 `raw is None` 定义单独的 `MISSING_ID` 分支。意外类型来自内部调用错误时应保留堆栈，避免用宽泛捕获把错误藏进坏行统计。
:::

[traceback 栈帧与异常信息](https://docs.python.org/zh-cn/3.12/library/traceback.html)

::: details 自测 · 如果把 try 放到整个 for 循环外面，最后的 8 还能被收集吗？
不能。第二行的异常会让控制流离开整个循环。外层捕获后从异常处理块之后继续，成功列表只剩 `[5]`。
:::

## 自己动手

在 `basics/b11_errors.py` 把 `except InvalidRow as error:` 下的 `print(error)` 暂时换成 `raise`，对照上面的异常链。恢复后再完成下面的统计。

给输入增加空字符串和 `" 9 "`。保留成功行，统计失败总数。

::: details 展开参考解法与验收结果
在循环前加 `failed = 0`，在 `except` 分支执行 `failed += 1`。应有 3 个失败、成功列表 `[5, 8, 9]`。若要让调用者决定是否跳过，可以返回 `(ids, failed)`。
:::

延伸阅读 · [错误和异常](https://docs.python.org/zh-cn/3.12/tutorial/errors.html)
