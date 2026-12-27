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

下面的独立示例只解析字符串，里面的导入和调用都不会真正执行。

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

两个调用都能找到，但它们未必调用同一个函数。`Name` 告诉我们这里直接用了一个名字。还要看这个名字在调用之前指向什么。`Attribute` 则需要另外确认对象类型，本例没有自动认定这种调用。

## 从定义找调用位置

<<< @/../examples/coding/mini/repo.py

先看 `checkout`。这里的名字表示创建教学副本，不会执行 Git 命令。只接受新建的空目录，以独占创建方式写入固定样本。`locate` 先用字符串筛选可能有定义的文件，再从语法树里寻找唯一的定义。第二遍扫描会检查每个课堂文件中的导入、别名、调用和重新赋值。找到多份定义时停止，请人澄清目标，避免默认改搜索结果的第一条。

实际读取一份临时副本，输出依次是定义位置、调用点和函数签名。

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

::: details ast.parse 会执行待分析模块里的代码吗？
本例只解析文本，没有导入目标模块。解析也可能因语法或输入规模失败。对外部仓库要限制文件范围和大小，解析失败时标记未覆盖的文件。
:::

::: details 能否根据这里返回的 callers 断言已经找到了全部调用方？
不能。它既会漏掉别名和属性调用，也可能把被局部变量遮蔽的同名函数误判成目标。当前样本只有直接调用才能得出预期结果。真实迁移还需使用语言服务、依赖解析和回归测试。
:::

## 两次都写 fetch，为什么只认第一次

下面是被分析的 `api.py` 文本。第一行把 `history.list_tasks` 在本文件里叫作 `fetch`。第三行把名字重新绑定到 `fallback`。直接搜索 `list_tasks(` 会漏掉第二行，搜索 `fetch(` 却会多算第四行。

```python [作为检索输入的四行源码]
from history import list_tasks as fetch
first = fetch(rows, user, 2)
fetch = fallback
second = fetch(rows, user, 2)
```

这个可独立在配套环境运行的例子用 `calls_in` 解析上面四行。参数里的 `history` 和 `list_tasks` 分别是模块名和原函数名。

```python [inspect_alias.py]
from coding.mini.repo import calls_in

source = """from history import list_tasks as fetch
first = fetch(rows, user, 2)
fetch = fallback
second = fetch(rows, user, 2)"""
print(calls_in(source, "history", "list_tasks"))
```

```text
[2]
```

`test_alias_reassignment_and_stale_line` 还把四行包在一个函数里，让导入和重新赋值都发生在函数内部。多出一行函数定义，结果变为 `api.py:3`，仍只有第一次调用。

## 找到调用点之后，再看第三个参数

下列三处都可能调用 `history.list_tasks`。先不管调用频率，看看能不能只读这一行就确定参数怎样绑定。

```text [三处调用的形状]
list_tasks(rows, user, 2)
list_tasks(rows, user, limit=2)
getattr(history, name)(rows, user, 2)
```

第一行按位置绑定，第二行按名字绑定。只要新参数插到了第三位，就可能只影响第一行。第三行用 `getattr` 在运行时从对象取出名字为 `name` 的属性，再调用它。若 `name` 来自配置，光看这一行无法知道调用的是哪个函数。

本章的静态搜索对第三种写法不作推断。报告里应写“两个已确定的调用形状，动态目标待核实”，并说明下一步可查哪些配置或运行用例。把零条静态命中解读成“肯定没用到”，可能让审查漏掉旧客户端。[下一页](./patch)用同一组输入演示错绑。

## 行号不是函数身份

同一个测试在 `history.py` 顶部增加两个空行，旧结果仍写着第 1 行。再次运行 `locate` 后定义位于第 3 行，函数正文和外部调用位置未改。旧行号随文件版本过期，不能拿着它直接执行替换。

这个检索器只处理样本中的显式导入、简单赋值与直接调用。遇到条件分支、跨模块再导出、运行时动态绑定等情况需要额外证据。没有找到调用点并不能证明没有人依赖它。

**从零开发一个 Coding Agent** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Python 3.12 AST](https://docs.python.org/zh-cn/3.12/library/ast.html) · [临时目录](https://docs.python.org/zh-cn/3.12/library/tempfile.html) · [上下文选择实验](./context)
