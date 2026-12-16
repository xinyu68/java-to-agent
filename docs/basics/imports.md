# 包、导入与模块查找

文件变多后，把“标题清理”放进包，导入端只需要知道对外暴露的名字。包可以把若干模块放在一个命名空间中，点号表示层级关系。

## 三个文件各自做什么

```text
basics/
  b09_imports.py
  textkit/
    __init__.py
    titles.py
```

`titles.py` 只负责处理文本。它不需要知道谁会调用它。

<<< @/../examples/basics/textkit/titles.py [textkit/titles.py]

`__init__.py` 在常规包第一次导入时执行。这里的单点表示当前包，`__all__` 列出想要公开导出的名字。

<<< @/../examples/basics/textkit/__init__.py [textkit/__init__.py]

右键运行外层入口。Python 默认会把直接运行的脚本所在目录放进模块搜索路径，所以能够在同级发现 `textkit`。

<<< @/../examples/basics/b09_imports.py [basics/b09_imports.py]

## 为什么单独运行包里的文件会失败

如果直接运行 `__init__.py`，它缺少上级包信息，相对导入可能提示 `attempted relative import with no known parent package`。请从外层入口发起导入。诊断导错包时，打印 `textkit.__file__` 看加载位置。循环依赖则把双方共享的数据结构移到第 3 个独立模块。

## 自己动手

添加 `textkit/slugs.py`，导出 `slug("Hello World")` 的结果 `hello-world`。

::: details 展开参考解法与验收结果
在新模块写 `def slug(text: str) -> str:`，函数体返回 `"-".join(text.lower().split())`。在包入口加 `from .slugs import slug` 并把名字加入 `__all__`。运行 `b09_imports.py` 时用 `textkit.slug` 验证。
:::

延伸阅读 · [包和相对导入](https://docs.python.org/zh-cn/3.12/tutorial/modules.html#packages)
