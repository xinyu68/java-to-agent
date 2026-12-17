# 项目结构与模块入口

在 Spring Boot 项目里常从一个 `main` 方法追踪启动过程。Python 会顺序执行文件顶层的语句，连导入模块也可能触发文件读写。入口和复用函数分开，测试时才能只调用需要的部分。

## 为什么要判断 `__name__`

<<< @/../examples/basics/b03_modules.py [basics/b03_modules.py]

作为入口脚本时，解释器把 `__name__` 设置为字符串 `"__main__"`，因而执行 `main()`。这里的函数名 `main` 只是惯例，换成 `run` 并同步修改调用也能运行。

假设同一目录下另有一个入口 `probe.py`，只有两行。

```python
import b03_modules
print(b03_modules.display_name("notes.md"))
```

两个入口分别在新的进程中执行。比较它们的输出，就能辨认哪些代码是导入也会执行的。

| 启动文件 | b03_modules 中的 `__name__` 值 | 第一行 | 第二行 |
|---|---|---|---|
| `b03_modules.py` | `"__main__"` | `加载 __main__` | `guide` |
| `probe.py` | `"b03_modules"` | `加载 b03_modules` | `notes` |

导入时，顶层的 `print` 会执行，两个函数会被定义。随后入口条件为假，`main()` 被跳过。控制权回到 `probe.py`，它才调用 `display_name("notes.md")`。重复导入通常复用本进程的模块缓存。

如果去掉 `if` 并直接在模块底部调用 `main()`，第二种方式会额外打印一行 `guide`。把打印替换成“启动 HTTP 服务器”，就能理解为什么测试文件只是导入应用也可能占住端口。

## 文件名也参与查找

避免把脚本命名为 `json.py`、`typing.py`、`fastapi.py`。脚本目录通常位于导入路径前面，同名文件会遮住库。若遇到 `partially initialized module`，先看 traceback 指向哪个文件，再检查是否发生循环导入。

::: details 自测 · 同一个 probe.py 连续写两次 import b03_modules，会打印几次“加载”？
在同一进程中按同一模块名正常导入，通常只打印一次。第二次找到缓存的模块对象就直接复用。重新启动脚本会创建新进程，加载提示才会再次出现。
:::

## 读懂配套工程

```text [工程结构]
basics/       基础练习
engineering/  配置、HTTP、测试与批处理
web/          可单独运行的接口实验
shelf/        完整文档服务的模块
tests/        接口与回归用例
main.py       完整服务的启动入口
```

## 自己动手

在 `basics` 目录新建 `probe.py`，填入前面的两行代码。用 PyCharm 分别右键运行这两个文件，先对照表格确认入口。

把加载提示移到 `main()` 里，分别运行入口和 `probe.py`。

::: details 展开参考解法与验收结果
直接运行时显示两行，导入时只显示 `notes`。任何会真正写文件、发请求的操作都值得做同样的检查。
:::

延伸阅读 · [Python 模块](https://docs.python.org/zh-cn/3.12/tutorial/modules.html)
