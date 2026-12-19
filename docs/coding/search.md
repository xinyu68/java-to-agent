# 实现代码仓库理解与上下文检索

你搜索 `list_tasks`，得到三个命中。一处定义函数，一处把它导入 API，还有一处真的调用它。若把三行一股脑发给模型，它能否看出新增参数会影响哪个调用方？

本章写一个小型检索器，让回答可以定位到**文件、行号、符号和必要源码**。它适合解释一个关键差别，文本命中与程序中的调用关系不是一回事。

## 先看要搜索的仓库

```text [运行时新建的三个文件]
history.py    定义 list_tasks，按 owner 取前 N 条
api.py        导入 list_tasks，沿用三个位置参数调用
metrics.py    定义 count_tasks，统计记录数
```

下面是临时仓库内的调用方，用来阅读依赖关系。它需要同目录的 `history.py`。单独复制到空目录运行会找不到 `history` 模块。想亲手运行时，直接从下一节的 `find_calls.py` 开始。

```python [api.py]
from history import list_tasks


def first_page(rows, user):
    return list_tasks(rows, user, 2)
```

第 1 行说明名字从哪里来，第 5 行告诉我们调用方仍然只传三个参数。若直接新增必填状态参数，就会破坏此处。一个有用的代码摘要应该保留这个调用约束。

## 先筛文件，再分析结构

Python 标准库的 `ast.parse` 可以把源码转成抽象语法树。阅读代码时，把节点名对应到一个最小例子。

| 源码 | 关注的节点 | 判定线索 |
|---|---|---|
| `def list_tasks(...):` | `FunctionDef` | 定义名等于目标 |
| `list_tasks(rows, user, 2)` | `Call`，其中函数为 `Name` | 直接调用 |
| `service.list_tasks(...)` | `Call`，其中函数为 `Attribute` | 需要进一步解析接收者 |
| `"list_tasks"` | `Constant` | 单纯的字符串 |

以下小程序在 PyCharm 中可以直接运行，无需教学工程。

```python [find_calls.py]
import ast

source = """from history import list_tasks
message = "list_tasks"
page = list_tasks(rows, user, 2)
other = service.list_tasks(rows, user, 2)
"""
for node in ast.walk(ast.parse(source)):
    if isinstance(node, ast.Call):
        print(node.lineno, type(node.func).__name__, ast.unparse(node.func))
```

```text
3 Name list_tasks
4 Attribute service.list_tasks
```

两个调用都能找到，但它们未必调用同一个函数。教学检索器只报告名字一致的直接调用，避免把所有同名方法都当成同一条依赖。

## 在配套代码里逐步执行

<<< @/../examples/coding/mini/repo.py

先看 `checkout`。这里的名字表示创建教学副本，不会执行 Git 命令。只接受新建的空目录，以独占创建方式写入固定样本。`locate` 先在文件中做字符串筛选，再通过 AST 收集定义与直接调用。找到多份定义时停止，请人澄清目标，避免默认改搜索结果的第一条。

在工程根目录新建一个练习脚本，运行后手动对照源文件。

```python [inspect_context.py]
from pathlib import Path
from tempfile import TemporaryDirectory
from coding.mini.repo import checkout, locate

with TemporaryDirectory() as folder:
    root = Path(folder)
    checkout(root)
    hit = locate(root, "list_tasks")
    print(hit["file"], hit["line"])
    print(hit["callers"])
    print(hit["definition"].splitlines()[0])
```

```text
history.py 1
['api.py:5']
def list_tasks(rows, owner, limit):
```

完整程序把定义正文与调用位置交给选择器。这里只传递调用位置，旧接口的兼容要求由任务描述与 `old_call` 测试补上。要诊断一次复杂的签名迁移，还应该提取具体调用参数，并区分位置参数和关键字参数。

## 如何迁移到真实 Java 与 Python 工程

先用 IDE 的查找用法与跳转定义建立基准。Java 遇到重载、接口实现或 Spring 注入，要检查实际绑定。Python 遇到别名导入、动态分派和装饰器，需要补充模块解析与可执行测试。语义搜索可以帮忙找“历史调查”对应的业务术语，找到候选后仍需核实符号及调用关系。

这个小程序每次线性扫描，遇到大仓库并不划算。可以按文件版本缓存符号、导入边和调用位置，变更时只更新受影响的条目。防止取回旧分支的定义比简单地增加返回条数更重要。

::: details 自测 · ast.parse 会执行待分析模块里的代码吗？
本例只解析文本，没有导入目标模块。解析也可能因语法或输入规模失败。对外部仓库要限制文件范围和大小，解析失败时标记未覆盖的文件。
:::

::: details 面试追问 · 能否根据这里返回的 callers 断言已经找到了全部调用方？
不能。它既会漏掉别名和属性调用，也可能把被局部变量遮蔽的同名函数误判成目标。当前样本只有直接调用才能得出预期结果。真实迁移还需使用语言服务、依赖解析和回归测试。
:::

## 自己动手

在独立的 `find_calls.py` 里将导入改为 `from history import list_tasks as fetch`，并把第三行改为 `page = fetch(rows, user, 2)`。试着预测文本检索和结构检索分别能看到什么。

::: details 参考解法与验收
文件仍有 list_tasks，因为导入行保留原名。调用节点的名字变成 fetch，当前匹配直接名称的实现会漏掉这条边。可以先解析 ImportFrom 的别名建立局部映射，再加入同名覆盖的反例。不要为了通过一个样本把所有 fetch 调用都归给 list_tasks。
:::

**从零开发一个 Coding Agent** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Python 3.12 AST](https://docs.python.org/zh-cn/3.12/library/ast.html) · [临时目录](https://docs.python.org/zh-cn/3.12/library/tempfile.html) · [上下文选择实验](./context)
