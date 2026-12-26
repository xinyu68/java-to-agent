# 项目结构与模块入口

文档列表里有一份 `notes.md`，页面只想显示 `notes`。如果清理文件名的[函数](./functions)和显示标题的代码分别写在两个文件里，一个文件怎样调用另一个文件里的函数？

## 两个文件，一次调用

一份包含 Python 代码的 `.py` 文件可以作为一个**模块**。这里有两个文件，放在同一个目录里。程序从 `show.py` 开始运行，这样的起点叫作**入口**。

```text [文件位置]
demo/
  labels.py
  show.py
```

**第一个文件 `labels.py` 提供函数。** `removesuffix(".md")` 去掉末尾的一段 `.md`，没有这个后缀就保留原文。这里的 `def` 只定义函数，函数体里的 `return` 要等到调用时才会执行。

```python [labels.py]
def display_name(filename):
    return filename.removesuffix(".md")
```

**第二个文件 `show.py` 使用函数。** `import labels` 的意思是导入 `labels` 模块，让当前文件可以用 `labels` 这个名字访问它。导入时写模块名，省略文件后缀 `.py`。

接着看 `labels.display_name("notes.md")`。点号左边是模块，点号右边是模块里的函数名，最后的括号里放入文件名。

```python [show.py]
import labels

title = labels.display_name("notes.md")
print(title)
```

在 PyCharm 中，右键 `show.py` 选择 **Run**，控制台会显示一行。

```text
notes
```

程序从 `show.py` 开始，遇到 `import labels` 后，先去执行 `labels.py`，把 `display_name` 这个函数准备好。随后回到 `show.py`，传入 `"notes.md"`，用 `title` 接收函数返回的 `"notes"`，最后打印它。

如果单独运行 `labels.py`，控制台没有程序输出。这个文件只定义了函数，里面没有调用，也没有 `print`。

### 怎样直接用函数名

`from labels import display_name` 可以读作“从 `labels` 模块中取出 `display_name`”。这样当前文件就可以直接用函数名。`as` 表示给导入的对象取一个在当前文件里使用的别名。

下面是三种独立的写法，每一行都处理同一个 `"notes.md"`，结果都是 `"notes"`。

| 导入语句 | 当前文件里可用的名字 | 调用方式 |
|---|---|---|
| `import labels` | `labels` | `labels.display_name("notes.md")` |
| `from labels import display_name` | `display_name` | `display_name("notes.md")` |
| `import labels as fmt` | `fmt` | `fmt.display_name("notes.md")` |

导入语句让一个名字指向某个对象，这个过程叫作**绑定**。只写第二种导入，当前文件就有了 `display_name`，但没有 `labels` 这个名字。此时再写 `labels.display_name(...)`，会看到 `NameError: name 'labels' is not defined`。

## 为什么要判断 `__name__`

假设写清理函数的人还留了一句 `print`，想直接运行这个文件看看效果。另一个文件导入它时，这句打印也会出现吗？

关键在于打印写在哪里。Python 会从上到下执行文件最外层的语句，这些语句叫作**顶层代码**。第一次正常导入一个模块时，它的顶层代码也会执行。想让其中一部分只在直接运行时执行，需要一个能区分这两种情况的条件。

Python 给每个模块准备了一个名叫 `__name__` 的变量。它的值是字符串，名字前后各有两个下划线。

| 启动方式 | `b03_modules.py` 里的 `__name__` |
|---|---|
| 直接运行 `b03_modules.py` | `"__main__"` |
| 在同目录的另一个文件里执行 `import b03_modules` | `"b03_modules"` |

因此，`if __name__ == "__main__":` 的意思就是“如果这个文件是本次运行的入口，就执行下面缩进的代码”。

### 同一个文件，两个入口

这组例子中的两个文件放在一起。`b03_modules.py` 采用和配套工程相同的逻辑，省略了函数签名里的[类型注解](./typing)。

```text [文件位置]
entry/
  b03_modules.py
  probe.py
```

**`b03_modules.py`** 的第一行在函数外面，能显示当前模块名。`main` 是这里定义的普通函数，只有最后一行的 `main()` 才会调用它。

```python [b03_modules.py]
print("加载", __name__)


def display_name(filename):
    return filename.removesuffix(".md")


def main():
    print(display_name("guide.md"))


if __name__ == "__main__":
    main()
```

**`probe.py`** 只想借用清理文件名的函数，传入自己的 `"notes.md"`。

```python [probe.py]
import b03_modules

print(b03_modules.display_name("notes.md"))
```

**直接运行 `b03_modules.py`**，结果有两行。

```text
加载 __main__
guide
```

第一行在定义函数之前就打印了。接着 Python 定义两个函数。文件末尾的条件成立，调用 `main()`，所以第二行显示 `guide`。

**直接运行 `probe.py`**，两行内容都变了。

```text
加载 b03_modules
notes
```

| 执行到哪里 | 发生了什么 |
|---|---|
| `probe.py` 的 `import` | 开始加载 `b03_modules.py` |
| `b03_modules.py` 的第一行 | 顶层的 `print` 打印 `加载 b03_modules` |
| 两个 `def` | 定义 `display_name` 和 `main`，暂时都没有调用 |
| 文件末尾的 `if` | 当前模块名是 `"b03_modules"`，条件为假，跳过 `main()` |
| 回到 `probe.py` | 调用 `display_name("notes.md")`，打印 `notes` |

可见，入口条件只管它下面那段缩进里的语句。文件第一行的 `print` 仍然会执行。假如文件末尾直接调用 `main()`，没有那层 `if`，运行 `probe.py` 就会依次看到 `加载 b03_modules`、`guide` 和 `notes`。

在 Java 里，常从 `main` 方法找启动逻辑。Python 会先执行入口文件的顶层代码，`main` 只是一个常见的函数名。用 `def run():` 定义函数、在入口条件里面调用 `run()`，效果一样。

## 导入两次，函数会执行几次

有时模块只应该提供函数，连“加载”也不需要打印给调用方。下面是这样的完整版本。`names.py` 把两句打印都放进了 `main`，同目录的 `report.py` 用两种写法导入它。

```python [names.py]
def display_name(filename):
    return filename.removesuffix(".md")


def main():
    print("加载", __name__)
    print(display_name("guide.md"))


if __name__ == "__main__":
    main()
```

```python [report.py]
import names
from names import display_name

print(display_name("a.md.md"))
```

运行 `report.py`，控制台只有这一行。

```text
a.md
```

这里有三个容易混淆的次数。

- **两条导入语句。** 第一条让当前文件拿到模块 `names`，第二条拿到其中的函数 `display_name`。
- **模块的顶层代码通常只执行一次。** 在同一解释器里，首次导入时，Python 会把模块记在一张表里。第二次按同一个模块名导入，可以直接使用已有的模块。这就是**模块缓存**。
- **清理函数只调用一次。** 两条导入语句都没有调用函数。最后一行调用一次，`removesuffix` 只去掉末尾的一个 `.md`，所以 `"a.md.md"` 变成了 `"a.md"`。

没有“加载”这一行，是因为新版本把打印放进了 `main`，导入时根本没调用它。即使只导入一次也一样。单独运行 `names.py` 时，仍然会依次看到 `加载 __main__` 和 `guide`。

这里用打印展示效果。真实项目里，启动服务、写文件、发送请求也可能因为写在顶层而在导入时发生。把这些动作放进函数，在入口处明确调用，其他文件就能单独使用需要的功能。

## 文件名也参与查找

直接运行 `show.py` 时，默认情况下，Python 会把脚本所在目录放在模块搜索路径的前面。这就是为什么第一个例子里能找到旁边的 `labels.py`。

同样的规则有时也会带来麻烦。假设项目里有一个 `json.py`，代码里的 `import json` 可能导入这个同名文件，结果找不到 Python 标准库提供的功能。`typing.py`、`fastapi.py` 等名字也容易和已有模块重名。

对于这里这些来自文件的模块，`labels.__file__` 可以查看它实际来自哪个文件。下一章会把这个用法和[包、相对导入、模块缓存](./imports)放在一起讲。

<a id="读懂配套工程"></a>

::: details 读懂配套工程
下载包中的 `basics/b03_modules.py` 对应第二组例子。`probe.py` 是本页展示调用方用法的小文件。各目录承担的工作不同，下面只列出几处常用入口。

```text [工程结构节选]
basics/       Python 基础示例
engineering/  配置、测试与批处理
web/          可单独运行的接口示例
shelf/        文档服务的模块
tests/        自动化测试
main.py       文档服务的启动入口
```

`main.py` 是项目选择的文件名。第一组的 `show.py` 和第二组的 `probe.py` 也都能作为入口，取决于这一次运行哪个文件。
:::

延伸查阅 · [Python 3.12 模块](https://docs.python.org/zh-cn/3.12/tutorial/modules.html) · [顶层代码环境与 `__main__`](https://docs.python.org/zh-cn/3.12/library/__main__.html)
