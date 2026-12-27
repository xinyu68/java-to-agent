# AI 如何理解一个代码仓库

你问助手“这个系统在哪里按用户过滤任务”，它找到了 `TaskController.get`，于是告诉你权限在 Java 控制器处理。打开实现，方法里只有一次转发。**它找到了入口，距离证明过滤发生的位置还差几步？**

读仓库时可以沿一条真实请求往下走。先找入口，再追踪用户身份怎样进入查询条件，最后用一条反例核实。阅读对象是[第十篇的原有单条查询](../hybrid/async)，第十一篇会单独给它扩展列表。

## 仓库检索的四种线索

| 检索方式 | 适合的起点 | 容易误判的地方 |
|---|---|---|
| 文件与目录 | `business`、`hybrid`、`production` | 文件名相似，实际启动入口不同 |
| 精确文本 | `/tasks`、`X-Demo-Key`、错误消息 | 路径可能分散在类与方法注解里 |
| 符号与引用 | `TaskController`、`Store.get` 的声明与调用 | HTTP 边界、反射、动态注册会中断符号链 |
| 语义或结构 | “查询我的历史记录”、路由装饰器、AST 调用节点 | 名称相关也可能只是测试、旧代码或另一个服务 |

某些助手会建立索引，某些助手按需搜索和读取。把上表当作可以显式要求的调查方法。看到它引用了一个文件，不应假设它已经遍历所有调用方。

## 从请求入口到实际取数

请求从 Java 的 `GET /tasks/{uid}` 进入。为了让例子可读，课堂用 `demo-a` 和 `demo-b` 指代两种身份。两端都使用本地教学数据。以下是按调用方向整理的阅读记录。

```text [从 Java 跳到 Python]
ClassroomFilter                 核对并保存课堂身份
  → TaskController.get          读取任务号并发起转发
  → PythonClient                转发 X-Demo-Key 请求头
  → hybrid/api.py               authenticated 解析身份，get 接收 user
  → production/jobs.py          Store.get 用 id 与 owner 两个条件查询
  → production/api.py           public 处理不可见结果并投影字段
```

为什么查到 `store.get` 还要继续看？调用处传入了用户，但被调方法可能没有使用它。下面三段节选来自不同文件，沿同一个值追踪。

```java [PythonClient.java · 转发请求头节选]
.setHeader("X-Demo-Key", (String) in.getAttribute("demoKey"))
```

```python [hybrid/api.py · 任务查询节选]
@app.get("/tasks/{uid}")
def get(uid: str, user: User):
    return public(store.get(user, uid))
```

```python [production/jobs.py · 查询条件节选]
def get(self, owner, uid):
    with self.engine.connect() as db:
        return db.execute(select(jobs).where(
            jobs.c.id == uid, jobs.c.owner == owner)).mappings().one_or_none()
```

最后一段才提供了“单条查询同时约束任务号和用户”的直接证据。若用户看不到记录，`public` 返回 404。这个结论不能直接推广到未来的列表查询，后者仍要检查自己的过滤条件与分页面向的用户范围。

## 只找调用表达式，绕开注释和字符串

AST 是抽象语法树。一个文件中可能有注释、字符串、函数名都包含 `get`。用语法树可以先只取实际写成调用表达式的节点，再从中筛选出路由与业务读取。下例只需 Python 3.12 标准库。

```python [find_calls.py]
import ast

source = """
# store.get("bob", uid)
@app.get("/tasks/{uid}")
def get(uid, user):
    return public(store.get(user, uid))
"""

tree = ast.parse(source)
found = []
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        found.append((node.lineno, ast.unparse(node.func)))

for line, name in sorted(found):
    print(line, name)
```

```text
3 app.get
5 store.get
```

逐行看这两个筛选条件。

1. `ast.Call` 代表函数调用。注释里的 `store.get` 不会生成这种节点。
2. `node.func` 是被调用的目标。`app.get` 和 `store.get` 都带点号，目标是 `ast.Attribute`。`public(...)` 也是调用，但这里用的是简单名字，会被第二个条件排除。
3. `ast.unparse` 把语法节点还原成可读的表达式。输出中的行号属于字符串样本，包括开头的空行。
4. 最后显式排序，避免把树的遍历顺序误认成执行顺序。装饰器用于注册路由，函数体内的 `store.get` 要在查询时才会运行。

对照 IDEA 的“查找用法”。编译器或 IDE 在类型可确定时，能区分不同类的同名方法。上面的脚本只能告诉你源代码中存在这种写法，不能证明 `store` 运行时一定是哪种实现。还要查看 `create_app` 的参数是从哪里传入的。

## 让助手提交可复查的阅读结果

下面的只读请求限定第十篇的原工程，避免把稍后新增的列表当成已有接口。

```text [仓库调查任务]
仅调查第十篇 hybrid 中 GET /tasks/{uid} 的读取链，不改文件。
从 Java 入口跟到 Python 查询。每一跳给出文件名、符号和传递的字段。
请分别列出能直接从代码确认的事实、需要启动服务才能验证的判断。
说明未命中时对外返回什么，以及如何用两个课堂身份复验。
```

一份有用的报告至少能回答三件事，身份是谁生成的、哪一行用到了它、缺少它会发生什么。若只给出“应该用了某某框架自动处理”，让助手补出调用位置或明确标为尚未确认。

::: details 为什么在 Java 里搜索完整路径可能找不到？
类上有 `@RequestMapping("/tasks")`，方法上只有 `@GetMapping("/{uid}")`。两个注解组合才构成实际入口。先搜稳定路径片段，再看方法和类上的注解。
:::

::: details 怎样减少向模型发送的代码，又能保留关键证据？
先给入口、请求字段、查询条件和相邻测试。涉及继承、依赖注入或动态路由时，再补运行时绑定位置。把每个片段对应到具体问题，比粘整份仓库更容易发现证据缺口。
:::

## 三个 get，哪些值得继续查

下面把调用目标还原成字符串，限定两种可能的存储对象写法。`ast.parse` 只解析代码，字符串里的函数不会被调用，样本也不需要真实数据库。

```python [receivers.py]
import ast

source = """store.get(user, uid)
self.store.get(user, uid)
cache.get(uid)"""

found = []
for node in ast.walk(ast.parse(source)):
    if isinstance(node, ast.Call):
        name = ast.unparse(node.func)
        if name in {"store.get", "self.store.get"}:
            found.append((node.lineno, name))
print(sorted(found))
```

```text
[(1, 'store.get'), (2, 'self.store.get')]
```

这次检索留下两个待核实的调用点。`cache.get` 不符合本次目标，仍可能出现在别的读取路径中。两个同名调用也不保证连接同一实例。

回到本篇的列表需求，真正能回答“查页和找游标时有没有限制所有人”的是 `coding/history/query.py` 的 `list_tasks`。以下两行分别来自其中的两条查询，`c` 表示任务表的列，`owner` 来自已解析的请求身份。

```python [源码中两个过滤条件的摘录]
query = select(*fields).where(c.owner == owner)
select(c.created, c.id).where(c.owner == owner, c.id == cursor)
```

主查询只给当前用户分配名额。第二行在当前用户范围内定位锚点，Alice 提交 Bob 的 04 也找不到。两行的作用在[执行查询时](./design)还会用真实 SQL 的条数核对。

**AI Coding 基础与底层原理** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Python 3.12 的 AST](https://docs.python.org/zh-cn/3.12/library/ast.html) · [Git 的代码搜索](https://git-scm.com/docs/git-grep) · [完整项目调查练习](./explore)
