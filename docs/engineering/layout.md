# 包结构与职责划分

单个脚本里，读文件、拼字典、打印结果放在一起很方便。一旦希望同一份逻辑既能批量导入，也能被 HTTP 接口调用，最先要拆开的是 I/O 和业务判断。

## 先定义模块的输入输出

我们先只写一个可复用的解析函数。输入一段文本，返回标题与正文。如果没有合法标题，抛一个带原因的异常。这个函数不用知道文件从哪来，也不需要启动 FastAPI。

<<< @/../examples/engineering/importer/parser.py [importer/parser.py]

先把文件留在一边，拿一行字符串走一遍这个函数。

```python
print(parse("# 接口规范\n\n  返回 JSON。\n"))
```

```text
('接口规范', '返回 JSON。')
```

`partition` 只在第一个换行处分开，得到 `"# 接口规范"`、`"\n"` 和 `"\n  返回 JSON。\n"`。中间的分隔符赋给 `_`，后面不再用它。标题去掉前缀，两端清除空白，正文内部的排版保留。

## 从一个空目录开始

在 PyCharm 新建普通 Python 项目，选 Python 3.12。右键项目根目录，选择 **New → Python Package**，命名为 `importer`。在包里新建 `parser.py`，写入上面的函数。再在包的**外面**建 `batch.py`，目录如下。

```text [练习目录]
batch.py
importer/
  __init__.py
  parser.py
```

先在 `batch.py` 写最短的一条调用，右键 Run。要验证模块从哪里加载，可在 `parse` 首行设断点再 Debug。

```python [batch.py]
from importer.parser import parse

title, body = parse("# 甲\n文")
print(title, len(body))
```

应该得到 `甲 1`。如果程序连断点都没进就报 `ModuleNotFoundError`，确认入口和 `importer` 是同级，避免把入口放进包内。整个实验不需要手工修改模块搜索路径。

## 用入口组装流程

下载包里的同一结构在 `engineering/` 下，入口名为 `e01_layout.py`。这个入口另外读取了随包提供的文件。若你刚建好空工程，上面的字符串已经可以替代那份文件。

<<< @/../examples/engineering/e01_layout.py [engineering/e01_layout.py]

```text
guide.md 接口规范 25
```

这次文件第一行仍是 `# 接口规范`，正文换成了 `使用 HTTP 传输 JSON。接口查询支持分页。` 这段文字。25 是清理后的字符数，包含空格和标点，不含标题。

入口文件承担了类似启动类的工作，决定调用哪个模块、从哪里读数据以及如何展示结果。

`importer/__init__.py` 标识常规包。`parser.py` 只依赖内置字符串操作，入口向内依赖它。将来解析 PDF 时，可以替换读取部分，并保持后续的校验和入库契约。

## 应当在哪一层处理错误

解析层指出“首行需要一级标题”，批处理层才知道是哪个文件。由批处理层把文件名和异常关联起来，未来用 HTTP 上传同一段文本时，接口层就可以选择合适的响应码。把 `print` 写进解析器会让测试和服务都被迫接受相同的输出形式。

## 用一个小接口倒过来控制依赖

假设新需求是“既统计文件，也统计 HTTP 上传后已经解码的一段文本”。可以给 `summarize` 传一个实现了 `read() -> str` 的对象。它无需关心输入来自哪里。

<<< @/../examples/engineering/e01a_boundary.py [engineering/e01a_boundary.py]

```text
('规范', 2)
('规范', 2)
```

`Protocol` 让类型检查器按对象的能力判断兼容性。和 Java 的显式接口实现相比，`LocalDocument` 无需写出继承关系，标准库的 `StringIO` 也可以直接传入。它不会在运行时替你验证返回值。这里的两个实现都返回已经解码的文字。若把 `StringIO` 换成 `BytesIO`，解析器会收到字节，错误边界就被推迟到了字符串操作处。

::: details PyCharm 小练习 · 不建文件能不能模拟一次读取失败？
在 `e01a_boundary.py` 末尾追加下面的类和调用，右键 Run。

```python
class Unavailable:
    def read(self) -> str:
        raise TimeoutError("读取超时")

try:
    summarize(Unavailable())
except TimeoutError:
    print("保留失败原因")
```

应输出“保留失败原因”。在 `parse` 的第一行打断点，这次失败不会进入解析器。若只需要处理一段现成文本，直接调用 `parse` 即可。出现多个可互换来源时，再引入读取接口。
:::

## 给每个来源保留一次处理结果

假设读取服务昨天很稳定，今天返回的三份数据里第二份超时。要求每个来源占一行，顺序不变。先在纸上走一遍，关心的指标是 `parse` 被调用几次。

| 来源 | 读取结果 | 进入解析器 | 摘要 |
|---|---|---|---|
| a.md | `"# 甲\n文"` | 是 | 甲，正文长度 1 |
| b.md | `TimeoutError` | 否 | 读取失败 |
| c.md | `"# 乙"` | 是 | 乙，正文长度 0 |

在自己的 `batch.py` 里补上 `from typing import Protocol`、前面的 `TextSource` 和练习中的 `Unavailable`。写一个接受 `dict[str, TextSource]` 的函数，返回每个来源的摘要字符串。把 `read` 和 `parse` 分开写，只在当前文件失败时跳过它。先独立完成，再看下面的参考实现。

::: details 对照实现 · 分别处理读取失败和标题错误
<<< @/../examples/engineering/e01b_batch.py [engineering/e01b_batch.py]

独立练习中保留自己写的 `TextSource`，省略 `from e01a_boundary import TextSource`。配套工程可以直接 Run 这个文件。手工反复调试时每次新建 `StringIO`，同一对象读到结尾后再读会得到空串。
:::

```text
a.md 甲 1
b.md 读取失败
c.md 乙 0
```

`TimeoutError` 继承自 `OSError`。它在读取阶段被捕获，`continue` 让本轮直接结束。把 `b.md` 换成 `StringIO("正文")` 后，输出应变成 `b.md 标题错误`，解析器断点命中次数从 2 变为 3。

这里刻意把两个 `try` 分开。`UnicodeDecodeError` 和标题解析错误都属于 `ValueError`，若在同一个 `except ValueError` 里都写“标题错误”，文件编码损坏时会把排查方向带偏。后面到[日志与异常现场](./logging)再给失败补批次号和堆栈。

## 选修 · 从平铺脚本到 src 布局

当前示例把 `e01_layout.py` 与 `importer/` 放在同一层。直接运行文件时，入口所在目录参与模块查找。后续如果多个应用都要安装并使用这套业务能力，可以改成如下独立包。这里展示迁移目标，不需要移动配套工程。

```text [一个准备发布的导入库]
pyproject.toml
src/
  importer/
    __init__.py
    parser.py
    service.py
    adapters.py
tests/
  test_parser.py
```

| 文件 | 对应的职责 | 允许依赖谁 |
|---|---|---|
| `parser.py` | 从 Markdown 提取标题 | 字符串规则 |
| `service.py` | 定义读取契约，组织解析和统计 | 解析器、读取契约 |
| `adapters.py` | 从磁盘、对象存储等来源读取 | 对应的 I/O 库 |
| 应用入口 | 从配置选择实现并处理错误 | 服务和具体适配器 |

`src` 是源码目录，导入路径仍从 `importer` 开始。打包工具需要知道包放在 `src` 下面，开发时通常把项目以可编辑方式安装到选定环境，交付前再测试安装后的包。仅在 IDE 中标记源码根目录，可能让本机跳转和运行都正常，却没有检查发布物中是否真的包含这个包。

延伸阅读 · [Python 打包指南的 src 布局对照](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/)

::: details 自测 · 只传入 "# 标题" 会抛异常吗？
不会。找不到换行时，`partition` 返回原字符串和两个空串。标题合法，返回 `("标题", "")`。草稿可以先有标题。若发布要求正文非空，可在发布步骤检查 `if not body`，避免草稿导入时被一同拒绝。
:::

## 自己动手

在 PyCharm 里调试 `e01_layout.py`，在调用 `parse` 时用 Step Into 进入解析器，返回后对照 `title` 和 `body`。

不创建文件，直接在入口里调用 `parse("# 说明\n正文")` 和 `parse("正文")`。为什么第二个输入必须失败？

::: details 展开参考解法与验收结果
第一个结果为 `('说明', '正文')`。第二个输入没有 `# ` 前缀，解析器抛出 `ValueError`。若上传源允许纯文本，应该单独设计标题来源，避免把第一行正文当标题后丢掉。
:::

延伸阅读 · [Python 包](https://docs.python.org/zh-cn/3.12/tutorial/modules.html#packages)
