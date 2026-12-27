# 读取接口与批处理

同一份文档，可能是编辑器里还没保存的草稿，也可能是磁盘上的文件。导入时只想得到标题和正文长度。怎样让两种来源共用一段处理逻辑？如果其中一个来源读不到，又该怎样保留其余文档的结果？

## 一段字符串也能像文件那样读

`io.StringIO` 把已有字符串包装成一个内存中的文本流。可以把它想成一份暂时不用写到磁盘的打开文件。`read()` 从**当前位置**一直读到末尾。`repr` 会把换行和空字符串显示出来，便于看清两次读取的差别。

```python
from io import StringIO

with StringIO("# 规范\n接口") as source:
    print(repr(source.read()))
    print(repr(source.read()))
    source.seek(0)
    print(repr(source.read()))
```

```text
'# 规范\n接口'
''
'# 规范\n接口'
```

第一次读完，光标已经在末尾。第二次读到的空字符串容易被误判成“原文没有标题”。`seek(0)` 能把这个流移回开头。网络流未必能回到开头，业务上要用两次原文时，可以把第一次的结果保存到变量里。

仅仅看见 `read` 这个方法名还不够。`StringIO` 读出文本，`BytesIO` 读出字节。后者需要知道编码才能还原文字。

```python
from io import BytesIO, StringIO

text = "接口"
with StringIO(text) as first, BytesIO(text.encode("utf-8")) as second:
    value = first.read()
    raw = second.read()
    print(type(value).__name__, len(value))
    print(type(raw).__name__, len(raw))
    print(raw.decode("utf-8"))
```

```text
str 2
bytes 6
接口
```

同样两个汉字，一个结果按字符数，一个按 UTF-8 字节数。接下来约定读取方负责解码，交给解析函数的一定是 `str`。

## 用一个小接口倒过来控制依赖

只要业务函数写的是 `source.read()`，由谁打开文件、原文存在内存还是磁盘，就能留给调用它的人决定。Python 用 [Protocol](../basics/protocols) 把这种要求写给读代码的人和类型检查器看。

- `class TextSource(Protocol)` 描述“能提供文本的对象”。`def read(self) -> str: ...` 只声明需要什么方法，省略号在这里是占位符。
- `LocalDocument(path)` 创建对象时把路径存在 `self.path` 里。等到调用 `read()` 才发生磁盘读取。`utf-8-sig` 会去掉文件开头可能存在的 UTF-8 标记，避免它挤到 `#` 前面。
- `summarize(source: TextSource)` 只用到上面的一个方法。`StringIO` 和 `LocalDocument` 都符合要求，即使它们没有显式继承 `TextSource`。这和 Java 常见的 `implements` 写法有些不同。

下面是一份独立的程序，已经包含[上一章的解析函数](./layout)。最后用 `TemporaryDirectory` 临时创建一个目录，退出 `with` 时自动清理里面的示例文件。

<<< @/../examples/engineering/e01_reading.py [engineering/e01_reading.py]

```text
('规范', 2)
('规范', 2)
```

两次调用只有读取那一步不同。第一条从内存读，第二条把带有 UTF-8 标记的文件还原成同样的文本。接着 `parse` 把 `"# 规范\n接口"` 拆成 `("规范", "接口")`，`len(body)` 得到 2。

还有个细节。`LocalDocument.read()` 每次都会重新打开文件，`StringIO.read()` 则会移动当前光标。两者都符合“读一次得到字符串”的约定，调用者不能据此推断它们可以反复读取。类型提示也不会在运行时自动把 `bytes` 转换为 `str`。

## 给每个来源保留一次处理结果

这次来了四份文档。我们想拿到四行报告，每行保留原来的文件名，失败的行也有位置。`Unavailable` 用来模拟读不到文件的来源，调用 `read()` 时立即抛出 `TimeoutError`，不用真的等待。

| 名字 | 读取时的情况 | 预期结果 |
| --- | --- | --- |
| `a.md` | `"# 甲\n文"` | 标题是甲，正文一个字 |
| `b.md` | 超时 | 记录读取失败，跳过解析 |
| `c.md` | `"# 乙"` | 有标题，正文长度为 0 |
| `d.md` | `"没有标题标记"` | 读到了字符串，标题格式不对 |

程序里的 `sources.items()` 每次给出一对名字和对象。第一个 `try` 负责读取，失败后的 `continue` 直接进入下一轮。第二个 `try` 负责解析。跟在 `except` 后面的 `else` 只在这个 `try` 正常结束时执行。

<<< @/../examples/engineering/e01_imports.py [engineering/e01_imports.py]

```text
a.md 甲 1
b.md 读取失败
c.md 乙 0
d.md 标题错误
```

沿着 `b.md` 走一遍。`TimeoutError` 是 `OSError` 的子类，会进入第一个 `except`。写入失败行后遇到 `continue`，连 `parse` 都没调用。下一轮 `c.md` 仍然能成功。`d.md` 则是在第二个 `try` 里抛出 `ValueError`。

只数前三份，读取 3 次，解析 2 次，报告有 3 行。假如第二份也成功读到了 `"无标题"`，那么前三份都会进入解析，第二行会变成 `b.md 标题错误`。这个区别决定了排查时该找存储服务，还是找生成文档的一方。

## 为什么要分开捕获异常

有一种很隐蔽的情况。文件存在，里面的字节却无法按约定解码。下面的 `b"\xff"` 表示值为 255 的一个字节，单独出现时无法按 UTF-8 解码。

```python
try:
    b"\xff".decode("utf-8")
except UnicodeDecodeError as error:
    print(type(error).__name__)
    print(isinstance(error, ValueError))
```

```text
UnicodeDecodeError
True
```

如果把读取和解析放进同一个 `try`，又只用 `except ValueError` 记录标题错误，坏编码也会被归到标题错误里。这里把两个步骤分开，能说清**失败发生时已经拿到了什么**。真正的错误细节可以留在[日志](./logging)里，报告只展示简短原因。

这批文档相互独立，允许部分成功。如果要发布一份必须完整的目录，可以先收集所有结果，只要存在失败就暂缓替换旧目录。逐项收集结果和整批能否发布是两个决策。

配套工程里的 `e01a_boundary.py` 和 `e01b_batch.py` 演示跨文件导入，后者只取上表前三份。页面上的两个完整版本已经把依赖展开，单独复制任意一份都能运行。

下一章要开始接触第三方库了。先看看[每个项目用哪个 Python、包安装到了哪里](./environment)。

延伸查阅 · [Python 文本流](https://docs.python.org/zh-cn/3.12/library/io.html#io.StringIO) · [结构化子类型](https://docs.python.org/zh-cn/3.12/library/typing.html#typing.Protocol) · [内置异常层次](https://docs.python.org/zh-cn/3.12/library/exceptions.html#exception-hierarchy)
