# 包、导入与模块查找

上页的 `labels.py` 和入口文件放在同一个目录，写 `import labels` 就能用。现在有好几个处理文本的文件，想把它们放进一个 `textkit` 目录。标题清理函数在里面的 `titles.py`，为什么外面可以直接写 `from textkit import clean_title`？

## 三个文件各自做什么

Python 用**包**把相关模块组织在一起。这里用最常见的普通包，目录里有一份特殊文件 `__init__.py`。首次导入这个包时，Python 会执行这份文件。它可以留空，也可以把包里常用的函数提供给外部。

```text [文件位置]
basics/
  b09_imports.py
  textkit/
    __init__.py
    titles.py
```

`b09_imports.py` 是这一组的运行入口。`textkit` 是包名，`textkit.titles` 是其中一个模块的完整名字。这里的点号分隔包名和模块名，对应目录里的 `textkit/titles.py`。

### 第一步，在 titles.py 定义函数

`textkit/titles.py` 负责把 `"  # 快速 开始  "` 清理成 `"快速 开始"`。这里将[字符串方法](./string-methods)分成三步写，便于看清中间的值。

```python [textkit/titles.py]
def clean_title(raw):
    line = raw.strip()
    title = line.removeprefix("# ")
    return title.strip()
```

第一步去掉整行两端的空格，得到 `"# 快速 开始"`。第二步去掉开头的 `"# "`。第三步再清理一次，处理井号后面有好几个空格的情况。词语中间的空格始终保留。

### 第二步，在 __init__.py 提供一个短名字

`textkit/__init__.py` 里的 `from .titles import clean_title` 可以分成两部分读。

- `.titles` 最前面的点号表示从**当前包**出发。当前包是 `textkit`，因此这里找的是 `textkit.titles`。
- `import clean_title` 从这个模块取出函数，让 `textkit` 包也能用 `clean_title` 这个名字访问它。

第二行的 `__all__` 是一个字符串列表，列出使用 `from textkit import *` 时要导出的名字。星号表示一次导入一批名字。本例的调用方会明确写出所需的名字。

<<< @/../examples/basics/textkit/__init__.py [textkit/__init__.py]

### 第三步，运行外层的 b09_imports.py

`import textkit` 让入口文件拿到包，`from textkit import clean_title` 让它拿到函数。最后一行的 `textkit.__file__` 是 Python 加载这个普通包时用到的文件路径。

<<< @/../examples/basics/b09_imports.py [basics/b09_imports.py]

在 PyCharm 中右键运行 `basics/b09_imports.py`，结果如下。第二行开头随项目位置变化，这里只保留末尾的相对位置。Windows 上也可能显示反斜杠。

```text
快速 开始
…/basics/textkit/__init__.py
```

页面上的 `titles.py` 和配套工程里的版本处理逻辑相同。工程把三次字符串调用写在同一行，还标出了参数和返回值的[类型](./typing)。

## 跟一次导入，看名字出现在哪里

入口文件先执行 `import textkit`。Python 找到 `textkit/__init__.py`，开始执行。运行到 `from .titles import clean_title` 时，又去加载 `textkit/titles.py`。函数定义好以后，Python 先回到 `__init__.py`，再回到最外层的 `b09_imports.py`。

现在同一个函数可以通过几种写法拿到。下面每行都是一套可以独立选择的导入和调用方式，假设 `raw` 是待清理的原始标题。

| 导入语句 | 调用方式 | 从哪里取得函数 |
|---|---|---|
| `import textkit` | `textkit.clean_title(raw)` | 包提供的名字 |
| `from textkit import clean_title` | `clean_title(raw)` | 直接拿到包提供的函数 |
| `from textkit.titles import clean_title` | `clean_title(raw)` | 从定义函数的模块里取 |

前两种写法依赖 `__init__.py` 里的导入语句。第三种写法直接指明 `titles` 模块，即使 `__init__.py` 是空文件也能找到函数。Python 在加载子模块前依然会先初始化父包。

::: details __all__ 决定哪些名字可以使用吗？
假设 `__init__.py` 保留 `from .titles import clean_title`，把导出列表写成 `__all__ = []`。此时 `from textkit import *` 不会带来这个函数，但明确写出 `from textkit import clean_title` 依然可用。

反过来，只写 `__all__ = ["clean_title"]`，没有导入函数，也没有名为 `clean_title` 的子模块，Python 不会自动去 `titles.py` 翻找这个名字。让包拥有函数的是最初那条导入语句。
:::

## 为什么单独运行包里的文件会失败

这三个文件挨得很近，但**从哪里开始运行**会影响导入结果。

| 运行的文件 | 结果 | 原因 |
|---|---|---|
| `basics/b09_imports.py` | 打印标题和包路径 | 通过包名 `textkit` 加载，能确定 `.titles` 属于哪个包 |
| `basics/textkit/titles.py` | 没有程序输出 | 文件里只有函数定义 |
| `basics/textkit/__init__.py` | 报 `ImportError` | 直接作为脚本运行时，`.titles` 找不到所属包 |

第三种情况在 Python 3.12 中的关键提示如下。

```text [错误信息]
ImportError: attempted relative import with no known parent package
```

`from .titles import clean_title` 叫作**相对导入**，这个“相对”指的是包的层级。一个点表示当前包，两个点表示上一级包。例如当前包是 `desk.textkit` 时，`.titles` 指向 `desk.textkit.titles`，`..titles` 指向 `desk.titles`。

`from textkit.titles import clean_title` 没有前导点号，从最外层包名开始，叫作**绝对导入**。这两种写法用的都是模块名。文件系统里的相对路径如 `./titles.py` 有另一套规则。仅仅更换工作目录，不能给直接运行的 `__init__.py` 补上包身份。

### 模块找不到，还是找到了同名文件

Python 自带的 `sys` 模块提供了一个列表 `sys.path`，里面是查找模块时会用到的路径。`import sys` 之后，`print(sys.path)` 可以显示当前环境里的这份列表。

默认直接运行 `b09_imports.py` 时，脚本所在目录 `basics` 会出现在模块搜索路径的前面，所以在它下面能找到 `textkit`。如果路径里有多个同名模块，实际加载的文件可能和预想不同。

| 看到的现象 | 它说明什么 | 本例中的判断依据 |
|---|---|---|
| `ModuleNotFoundError: No module named 'textkit'` | 连名叫 `textkit` 的包或模块都没找到 | 包所在的上一级目录 `basics` 是否在搜索范围内 |
| `ImportError: cannot import name 'clean_title'` | 已经找到模块，但拿不到所需名字 | `__init__.py` 是否提供了函数，模块是否还在初始化 |
| 名字相同，功能却和预期不同 | 可能导入了另一个同名文件 | 本例的 `textkit.__file__` 应指向该项目的 `textkit/__init__.py` |

## 为什么重新导入后没有重新初始化

上一章的[模块缓存](./modules)也适用于包。`sys` 模块里还有一张字典 `sys.modules`，键是完整模块名，值通常是已加载的模块对象。`textkit` 和 `textkit.titles` 各有一个键。

下面这个入口 `inspect_text.py` 和 `b09_imports.py` 同级，使用本页开头那两份 `textkit` 文件。它不依赖前一个入口运行过。这里还用到三个名字。

- `importlib.import_module("textkit")` 按字符串里的名字导入包，并返回包对象。
- `titles.__package__` 给出本例中 `titles` 模块所属的包名。
- `is` 检查左右两边是否指向同一个对象。

```python [inspect_text.py]
import importlib
import sys

import textkit
from textkit import clean_title

again = importlib.import_module("textkit")
titles = sys.modules["textkit.titles"]
print(again is textkit)
print(titles.__package__)
print(clean_title is titles.clean_title)
```

运行 `inspect_text.py` 的结果如下。

```text
True
textkit
True
```

第一行表明这一次得到了之前加载的同一个包。第二行说明 `titles` 属于 `textkit`。第三行说明从包拿到的函数与原模块里的函数是同一个对象，导入一个新名字没有复制函数。

缓存属于当前解释器。在 PyCharm 里重新运行脚本，通常会启动新的 Python 进程，模块会重新加载。一直开着的 Python 控制台可能仍持有旧对象。同一个源文件如果分别以 `__main__` 和包内模块名加载，也可能执行两次，因为缓存按模块名区分。

## 追一次循环导入

假设有个导出功能，空标题要显示“无标题”。`exporter.py` 想调用 `titles.py` 中的清理函数，`titles.py` 又想读取 `exporter.py` 中的默认标题。两个模块在导入时互相依赖，这叫作**循环导入**。

下面是独立的一组文件，和前面的 `textkit` 包无关。三个文件在同一个目录里。入口是 `demo.py`，这组代码展示错误发生的位置。

```text [文件位置]
broken/
  demo.py
  exporter.py
  titles.py
```

**`demo.py`** 导入导出模块，准备打印预览。

```python [demo.py]
import exporter

print(exporter.preview())
```

**`exporter.py`** 先导入清理函数，再给默认标题赋值。大写的 `DEFAULT` 只是一个变量名，按惯例表示这里保存的是固定值。

```python [exporter.py]
from titles import clean

DEFAULT = "无标题"


def preview():
    return clean("  ")
```

**`titles.py`** 第一行就需要这个默认值。

```python [titles.py]
from exporter import DEFAULT


def clean(raw):
    title = raw.strip()
    if not title:
        return DEFAULT
    return title
```

运行 `demo.py` 时，CPython 3.12 在 `titles.py` 第一行中断。下面只列出报错里的关键部分，省略具体文件路径。

```text [错误信息节选]
ImportError: cannot import name 'DEFAULT' from partially initialized module 'exporter'
```

`partially initialized` 的意思是“只初始化了一部分”。Python 开始加载模块时，会先把模块对象放进缓存，再执行文件里的代码。这样会出现一个短暂的状态，模块已经找到了，里面的名字还没全部准备好。

| 顺序 | 当前正在执行 | 还在等什么 |
|---|---|---|
| 1 | `demo.py` 导入 `exporter` | 等导出模块加载完成 |
| 2 | `exporter.py` 的第一行导入 `clean` | 等 `titles.py` 提供函数，下一行的 `DEFAULT` 还没赋值 |
| 3 | `titles.py` 的第一行导入 `DEFAULT` | 缓存里有 `exporter`，里面还没有 `DEFAULT`，导入失败 |

程序还没走到 `preview()` 的调用。问题发生在导入阶段，两个模块互相引用时，其中一方过早读取了另一方尚未准备好的名字。

### 默认标题单独放在哪里

让默认值单独放在 `defaults.py` 中，清理函数只需要从它取值。下面是一套完整的文件。两个入口分别从导出模块、标题模块开始，便于对照顺序的影响。

```text [文件位置]
fixed/
  defaults.py
  titles.py
  exporter.py
  by_exporter.py
  by_titles.py
```

**`defaults.py`** 只提供默认标题，不导入其他业务文件。

```python [defaults.py]
DEFAULT = "无标题"
```

**`titles.py`** 只向 `defaults` 取值。

```python [titles.py]
from defaults import DEFAULT


def clean(raw):
    title = raw.strip()
    if not title:
        return DEFAULT
    return title
```

**`exporter.py`** 只向 `titles` 取函数。

```python [exporter.py]
from titles import clean


def preview():
    return clean("  ")
```

**`by_exporter.py`** 先导入导出模块。

```python [by_exporter.py]
import exporter

print(exporter.preview())
```

**`by_titles.py`** 先导入标题模块，再导入导出模块。

```python [by_titles.py]
import titles
import exporter

print(exporter.preview())
```

分别运行这两个入口，每次都只显示同一行。

```text
无标题
```

`exporter` 依赖 `titles`，`titles` 依赖 `defaults`，没有模块再回头向 `exporter` 要东西。两次运行时，`clean("  ")` 都得到空字符串，再返回默认的“无标题”。

仅把旧版的 `DEFAULT` 提到导入语句上方，先导入 `exporter` 时也可能成功。但如果先导入 `titles`，就变成 `exporter` 提前读取尚未定义的 `clean`。调整依赖关系能让两个入口得到一致的结果。

::: details 再看一个短例子，怎样通过包名调用网址处理函数
这是一组独立文件。`links/slugs.py` 把英文标题转成适合放在网址中的短名称。`lower` 变小写，`split()` 按空白分词，`"-".join(...)` 用短横线连接各个单词。

```python [links/slugs.py]
def slug(text):
    words = text.lower().split()
    return "-".join(words)
```

`links/__init__.py` 把这个函数提供给包外的调用者。

```python [links/__init__.py]
from .slugs import slug

__all__ = ["slug"]
```

与 `links` 目录同级的 `make_link.py` 是入口。

```python [make_link.py]
import links

print(links.slug("Hello World"))
```

运行 `make_link.py` 的结果如下。

```text
hello-world
```

调用方只用到 `links.slug`。如果以后函数定义所在的文件换了名字，只要包仍提供相同的函数名和调用方式，入口文件就可以保持原样。
:::

包把几个模块组织在一起。下一章从一份文档出发，介绍[类与实例](./classes)怎样把一份数据和操作这份数据的方法放在一起。

延伸查阅 · [Python 3.12 包与相对导入](https://docs.python.org/zh-cn/3.12/tutorial/modules.html#packages) · [模块缓存](https://docs.python.org/zh-cn/3.12/reference/import.html#the-module-cache) · [模块搜索路径](https://docs.python.org/zh-cn/3.12/library/sys_path_init.html)
