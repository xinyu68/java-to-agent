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
