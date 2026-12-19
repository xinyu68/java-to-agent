# 包、导入与模块查找

文件变多后，把“标题清理”放进包，导入端只需要知道对外暴露的名字。包可以把若干模块放在一个命名空间中，点号表示层级关系。

## 三个文件各自做什么

```text [目录结构]
basics/
  b09_imports.py
  textkit/
    __init__.py
    titles.py
```

`titles.py` 只负责处理文本。它不需要知道谁会调用它。

<<< @/../examples/basics/textkit/titles.py [textkit/titles.py]

`__init__.py` 在常规包第一次导入时执行。这里的单点表示当前包。`from .titles import clean_title` 让包本身拥有这个名字，`__all__` 则限定 `from textkit import *` 会导出哪些名字。

<<< @/../examples/basics/textkit/__init__.py [textkit/__init__.py]

外层的 `b09_imports.py` 是入口。Python 默认会把直接运行的脚本所在目录放进模块搜索路径，所以能够在同级发现 `textkit`。

<<< @/../examples/basics/b09_imports.py [basics/b09_imports.py]

## 跟一次导入，看名字出现在哪里

1. `import textkit` 首次加载包，触发 `__init__.py`，后者导入 `titles.py` 中的 `clean_title`。
2. 此时 `textkit.clean_title` 已经可用。`from textkit import clean_title` 又在入口模块里绑定了短名字。两种写法指向同一个函数。
3. 输入 `"  # 快速 开始  "`，先去掉两端空格，再去掉精确的 `"# "` 前缀。中间的空格保留。第二行显示实际加载的包入口位置，下面省略机器相关的部分。

```text
快速 开始
…/basics/textkit/__init__.py
```

如果第二行变成了同目录的 `textkit.py` 或另一个环境中的同名库，应该先查模块搜索路径。

## 为什么单独运行包里的文件会失败

如果直接运行 `__init__.py`，它缺少上级包信息，相对导入可能提示 `attempted relative import with no known parent package`。请从外层入口发起导入。诊断导错包时，打印 `textkit.__file__` 看加载位置。循环依赖则把双方共享的数据结构移到第 3 个独立模块。

## 为什么重新导入后没有重新初始化

把下面几行加在 `b09_imports.py` 末尾。入口已经导入了 `textkit` 和 `clean_title`。

```python
import importlib
import sys

again = importlib.import_module("textkit")
titles = sys.modules["textkit.titles"]
print(again is textkit)
print(titles.__package__, clean_title is titles.clean_title)
```

```text
True
textkit True
```

第一次导入时，解释器先按完整模块名检查 `sys.modules`。未命中才进入查找与加载过程。找到模块后，通常会先创建模块对象并放入缓存，再执行其顶层代码。以后在同一个解释器里按同名导入，就能取回这个对象。

因此改完文件后，仍在运行的调试会话可能保留旧对象。初学时最稳妥的验证方法是停止程序再右键运行。直接删除缓存项后重新加载，旧调用者可能仍持有原来的函数，导致两套状态并存。缓存按名称区分，同一文件分别作为 `__main__` 和包模块运行，也可能执行两次顶层代码。

`titles.__package__` 是 `textkit`。在这个包中的模块里，`from .titles import clean_title` 以当前包为基准，`..` 表示上一级包。仅修改工作目录无法为一个直接运行的脚本补出正确的包身份。

## 追一次循环导入

在空白练习目录中，新建三个同级文件。运行入口 `demo.py`，只在这个练习目录复现错误。

```python [demo.py]
import exporter

print(exporter.preview())
```

```python [exporter.py]
from titles import clean

DEFAULT = "未命名"


def preview():
    return clean("  ")
```

```python [titles.py]
from exporter import DEFAULT


def clean(raw):
    return raw.strip() or DEFAULT
```

`exporter` 已放进缓存，但还停在第一行，`DEFAULT` 尚未创建。`titles` 立刻反过来读取这个名字，CPython 3.12 会提示 `cannot import name 'DEFAULT' from partially initialized module 'exporter'`。仅仅有循环引用并不一定报错，关键在于初始化完成前是否访问了尚未绑定的名字。

::: details 自测 · 把 DEFAULT 上移一行就够了吗？
从 `demo.py` 运行可能通过。但换个入口先导入 `titles`，`exporter` 又会尝试过早读取 `clean`。更稳妥的做法是把 `DEFAULT = "未命名"` 移到同级 `defaults.py`，在 `titles.py` 写 `from defaults import DEFAULT`，在 `exporter.py` 删除原常量定义。依赖顺序变为入口、导出、标题、默认值。再次运行入口，应当输出 `未命名`。
:::

[Python 3.12 导入系统与模块缓存](https://docs.python.org/zh-cn/3.12/reference/import.html#the-module-cache)

::: details 自测 · 保留 import 语句，只把 `__all__` 改成空列表，显式导入还行吗？
仍然可以。显式的 `from textkit import clean_title` 会取包中已绑定的名字。若删掉包入口里的导入语句，只保留 `__all__`，它不会替你创建函数。
:::

## 自己动手

用 PyCharm 右键运行 `basics/b09_imports.py`，核对第二行指向哪个文件。在两条导入后加 `print(clean_title is textkit.clean_title)`，应为 `True`。

添加 `textkit/slugs.py`，导出 `slug("Hello World")` 的结果 `hello-world`。

::: details 展开参考解法与验收结果
在新模块写 `def slug(text: str) -> str:`，函数体返回 `"-".join(text.lower().split())`。在包入口加 `from .slugs import slug` 并把名字加入 `__all__`。运行 `b09_imports.py` 时用 `textkit.slug` 验证。
:::

延伸阅读 · [包和相对导入](https://docs.python.org/zh-cn/3.12/tutorial/modules.html#packages)
