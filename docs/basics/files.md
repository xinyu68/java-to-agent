# 文件读写、with 与路径

前面处理文档时，标题和正文都写在引号里。如果文字已经保存在一个文件里，怎样交给 `strip()`、`splitlines()` 这些熟悉的方法处理？

先看打开、读取、关闭三个动作。第一个例子直接读取正在运行的 Python 源文件，后面的写入都发生在临时目录里，不需要准备样本文件。

## with 在哪里关闭文件

`open` 是 Python 自带的函数。把文件的位置交给它，默认会以读取文本的方式打开文件，得到一个**文件对象**。文件对象可以读取内容，也能告诉我们它是否已经关闭。

在 PyCharm 中运行一个保存好的 `.py` 文件时，`__file__` 表示这份源文件的路径。下面用它读取程序自己的代码。`encoding="utf-8"` 表示按 [UTF-8](./encoding#bytes) 把字节读成字符串。

把第一行分成三部分读。

- `with` 开始一段使用文件的代码。
- `open(...) as stream` 打开文件，把得到的文件对象交给名字 `stream`。
- 冒号后缩进的几行属于这段代码。离开缩进范围时，Python 会让文件对象关闭。

```python
with open(__file__, encoding="utf-8") as stream:
    print(stream.closed)
    text = stream.read()

print(stream.closed)
print(len(text) > 0)
```

```text
False
True
True
```

第一行输出时，文件开着，`stream.closed` 是 `False`。`read()` 把文件里剩余的文字读出来，交给 `text`。第二个 `print(stream.closed)` 已经退回最左边，文件在这条语句执行之前就关好了。

最后一行仍然能计算长度。文件关闭后不能再用这个 `stream` 读内容，但前面已经读到的字符串仍然可以使用。

这和 Java 的 `try-with-resources` 很像。即使读取期间发生异常，成功进入的文件管理块也会在退出时关闭文件。异常本身仍然会向外传播，[异常处理](./errors)里的 `except` 可以决定怎样处理它。

::: details 为什么在 Python 控制台里会看到 __file__ 没有定义？
交互式控制台里输入的语句通常没有对应的脚本文件。此时直接使用 `__file__` 可能得到 `NameError`。第一段的运行环境是保存好的 Python 文件，下面的临时文件例子不依赖这个名字。
:::

## 读一行、读到末尾，再读一次

打开一个文件后，文件对象会记住**下一次从哪里读**。可以把这个位置理解成书签。`readline()` 读一行，通常连同结尾的换行符一起取出。`read()` 不指定长度时，从当前位置读到文件末尾。

为了让下面的输入完全可见，先用标准库 `io` 里的 `StringIO`。它把一段已有的字符串当成一个能读写的内存文本流，支持这些相同的读取方法。`repr` 能把换行和空字符串显示出来。

```python
from io import StringIO

with StringIO("标题\n甲\n乙") as stream:
    print(repr(stream.readline()))
    print(repr(stream.read()))
    print(repr(stream.read()))
```

```text
'标题\n'
'甲\n乙'
''
```

第一次读完，位置已经到了“甲”之前。第二次把剩下的内容全部读完。第三次已经没有文字可读，得到空字符串。`readline()` 读到空白行时可能得到 `'\n'`，读到文件末尾才是 `''`。

### 文件有很多行时

只想看每一行的标题，可以直接用 `for` 遍历文本流。每轮获得下一行，遇到末尾自动结束。`rstrip("\n")` 只去掉行尾的换行符，保留标题前后的空格。

```python
from io import StringIO

with StringIO("入门\n\n  接口\n") as stream:
    for number, line in enumerate(stream, 1):
        title = line.rstrip("\n")
        print(number, repr(title))
```

```text
1 '入门'
2 ''
3 '  接口'
```

第二行确实存在，只是去掉换行后没有文字。第三行前面的两个空格保留了下来。处理磁盘文件时同样可以遍历 `open` 返回的文本流，避免先把整份文件读进一个大字符串。

## 用 Path 表示文件位置

标准库 `pathlib` 里的 `Path` 把路径表示成一个对象。`Path("data")` 表示一个叫作 `data` 的相对路径。在路径对象上写 `/` 表示拼接下一段路径，Python 会按所在系统处理分隔符。

```python
from pathlib import Path

path = Path("data") / "guide.md"
print(path.name)
print(path.stem)
print(path.suffix)
print(path.parent.name)
```

```text
guide.md
guide
.md
data
```

这段程序没有在磁盘上创建目录或文件。光看一段路径，就能拆出文件名 `name`、去掉最后一个后缀的名字 `stem`、后缀 `suffix` 和上一级路径 `parent`。

## 选择文件路径的基准

相对路径有一个容易忽视的问题。`data/guide.md` 要从哪里开始找？这取决于程序的**当前工作目录**。在 PyCharm 的运行配置里，它叫作 `Working directory`。`Path.cwd()` 可以读取这个位置。

假设项目里的文件按下面的方式摆放。

```text [文件位置]
notes/
  basics/
    show.py
    data/
      guide.md
```

| `show.py` 的写法 | 工作目录为 `notes` | 工作目录为 `notes/basics` |
|---|---|---|
| `Path("data") / "guide.md"` | 查找 `notes/data/guide.md`，找不到 | 找得到 |
| 从 `show.py` 的上一级目录开始拼接 | 找得到 | 找得到 |

随脚本一起分发的文件适合以脚本自身为基准。`Path(__file__).resolve()` 得到当前脚本解析后的绝对路径，再取 `.parent` 就是所在目录。

```python
from pathlib import Path

script = Path(__file__).resolve()
source = script.parent / "data" / "guide.md"
print(source.is_absolute())
print(source.parent.name)
print(source.name)
```

```text
True
data
guide.md
```

这个例子只计算位置，没有打开文件。`is_absolute()` 的结果为真，只能说明这是绝对路径。文件是否实际存在可以看 `source.is_file()`。真正读取时，文件仍可能已经被移走，`FileNotFoundError` 由读取操作报告。

## 写入、追加，再读回来

写文件需要告诉 `open` 打开模式。`path.open(...)` 是路径对象上的便捷写法，和 `open(path, ...)` 在这里作用相同。

| 模式 | 含义 | 同名文件已经存在时 |
|---|---|---|
| `"r"` | 读取，默认模式 | 保留内容，从开头读 |
| `"w"` | 写入 | **成功打开时就清空旧内容** |
| `"a"` | 追加 | 把新文字写到末尾 |
| `"x"` | 只创建新文件 | 报 `FileExistsError`，避免意外覆盖 |

下面引入标准库 `tempfile` 里的 `TemporaryDirectory`。外层 `with` 创建一个临时目录，把目录名交给 `folder`。每个内层 `with` 分别管理一次文件打开和关闭。离开外层后，临时目录及其内容会被清理。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as folder:
    path = Path(folder) / "notes.txt"
    with path.open("w", encoding="utf-8") as f:
        f.write("标题\n")
    with path.open("a", encoding="utf-8") as f:
        f.write("正文")
    with path.open(encoding="utf-8") as f:
        print(repr(f.read()))
    print(path.is_file())

print(path.exists())
```

```text
'标题\n正文'
True
False
```

`write` 只写收到的文字，不会自动换行。标题和正文能分成两行，是因为第一次写入的字符串末尾有 `\n`。`is_file()` 执行时文件已经关闭，仍然存在。最后的 `exists()` 在临时目录清理之后执行，所以得到 `False`。

### 小文件的简写

如果目的只是一次写入或读取全部文本，`write_text` 和 `read_text` 会负责打开、操作和关闭。`write_text` 返回写入的字符数，已有内容会被覆盖。`read_bytes` 则直接返回字节。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as folder:
    path = Path(folder) / "note.txt"
    size = path.write_text("中A", encoding="utf-8")
    print(size)
    print(path.read_text(encoding="utf-8"))
    print(len(path.read_bytes()))
```

```text
2
中A
4
```

这里写入了两个字符，文件占四个字节。读写层次不同，和[字符与字节的例子](./encoding#bytes)正好对应。

## 从一个目录依次取出标题

`root.glob("*.md")` 选出这一层目录里名字以 `.md` 结尾的路径，星号可以匹配文件名的前半部分。文件系统提供的顺序未必固定，所以用 `sorted` 排好再读。这里的临时目录只有两个格式正确的文件。

<<< @/../examples/basics/b12_notes.py [basics/b12_notes.py]

```text
guide.md 接口规范
index.md 数据库索引
```

每轮只读第一行。离开内层 `with` 后，文件已经关闭，`heading` 仍然保存着刚读到的内容。`removeprefix("# ")` 去掉开头的标记，`strip` 去掉多余空白。真实目录里还可能有同名后缀的子目录，读取前可用 `path.is_file()` 筛选。

<a id="从一段原文得到-json"></a>
<a id="分清四种转换"></a>
<a id="一个常见的覆盖事故"></a>
<a id="选修-·-一份带中文、逗号和换行的-csv"></a>

这里打印了标题。若还要把文件名、标题和正文一起交给另一个程序，下一章会把它们组织成 [JSON](./json)。按问题查阅也可以直接看[四种 JSON 转换](./json#four)、[更新失败时保住旧内容](./json#replace)或[CSV 的跨行字段](./csv)。

延伸查阅 · [Python 3.12 文件读写](https://docs.python.org/zh-cn/3.12/tutorial/inputoutput.html#reading-and-writing-files) · [路径对象](https://docs.python.org/zh-cn/3.12/library/pathlib.html) · [临时目录](https://docs.python.org/zh-cn/3.12/library/tempfile.html#tempfile.TemporaryDirectory)
