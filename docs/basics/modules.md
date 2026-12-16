# 项目结构与模块入口

在 Spring Boot 项目里常从一个 `main` 方法追踪启动过程。Python 会顺序执行文件顶层的语句，连导入模块也可能触发文件读写。入口和复用函数分开，测试时才能只调用需要的部分。

## 读懂配套工程

```text
basics/       基础练习
engineering/  配置、HTTP、测试与批处理
web/          可单独运行的接口实验
shelf/        完整文档服务的模块
tests/        接口与回归用例
main.py       完整服务的启动入口
```

## 为什么要判断 `__name__`

<<< @/../examples/basics/b03_modules.py [basics/b03_modules.py]

在 PyCharm 右键运行上面的文件。作为入口脚本时，解释器把 `__name__` 设置为字符串 `"__main__"`，因而执行 `main()`。这里的函数名 `main` 只是惯例，换成 `run` 并同步修改调用也能运行。

在同一目录新建 `probe.py`，写下下面两行，改为运行它。

```python
import b03_modules
print(b03_modules.display_name("notes.md"))
```

此时先出现 `加载 b03_modules`，最后是 `notes`。导入会执行模块顶层代码，函数的定义会被创建，入口保护内的演示调用则被跳过。重复导入通常复用本进程的模块缓存。

## 文件名也参与查找

避免把脚本命名为 `json.py`、`typing.py`、`fastapi.py`。脚本目录通常位于导入路径前面，同名文件会遮住库。若遇到 `partially initialized module`，先看 traceback 指向哪个文件，再检查是否发生循环导入。

## 自己动手

把加载提示移到 `main()` 里，分别运行入口和 `probe.py`。

::: details 展开参考解法与验收结果
直接运行时显示两行，导入时只显示 `notes`。任何会真正写文件、发请求的操作都值得做同样的检查。
:::

延伸阅读 · [Python 模块](https://docs.python.org/zh-cn/3.12/tutorial/modules.html)
