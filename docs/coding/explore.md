# 如何让 AI 快速理解陌生项目

拿到“我的调查记录”需求后，Agent 很快说“找到 `/tasks` 了，可以在这里加列表”。你打开它指向的文件，发现这是第九篇的服务。路径看起来一样，当前正在运行的进程却根本没有导入这个文件里的应用入口。

**读仓库时先证明哪段代码会执行。** 本章只追一条业务路径，形成能让另一位开发者复查的调用链。

## 第一步，从运行配置反查入口

同一个仓库保留了多个阶段的教学工程。PyCharm 的启动脚本、IDEA 的主类与模块名，能帮我们把旧入口和新入口分开。

| 运行目标 | 关键代码 | 负责什么 |
|---|---|---|
| 第十篇 `main_hybrid.py` | `hybrid/api.py` 的 `create_app` | 原有调查任务，服务端口 8020 |
| 第十篇 `BusinessApplication` | `hybrid/business` 的 `TaskController` | Java 业务入口，端口 8021 |
| 本篇 `main_history.py` | `coding/history/api.py` 的 `history_app` | 在独立的临时库上增加列表，端口 8030 |
| 本篇 `HistoryApplication` | `coding/history/java` 的 `HistoryController` | 独立演练 Java 列表转发，端口 8031 |

前两行能受理任务、按已知编号读取详情。后两行提供新增的列表能力。本篇的独立入口保留原教程的运行方式，实际工作的改动应遵循已有服务的模块边界。

## 第二步，找对 HTTP 方法和路由

先搜索 `"/tasks"`，再核对 Java 的类级映射与方法级映射。Python 端装饰器上的动词同样重要。下面两行分别对应受理和读取详情，均来自第十篇。

```python [hybrid/api.py · 路由节选]
@app.post("/tasks", status_code=202)
def submit(batch: Batch, user: User, key: Key, request: Request):
    ...

@app.get("/tasks/{uid}")
def get(uid: str, user: User):
    return public(store.get(user, uid))
```

`POST /tasks` 给出新任务号，`GET /tasks/{uid}` 要求调用者先知道任务号。两者都不能满足“找回忘记任务号的历史记录”。所以补一个 `GET /tasks` 可以保留原有两条路由。

下面的配套代码创建临时库，把两套应用中以 `/tasks` 开头的“方法、路径”放进集合。`after - before` 表示只在新版出现，反过来就是被删除的路由。它不发送网络请求。

```python [read_routes.py]
from pathlib import Path
from tempfile import TemporaryDirectory

from coding.history.api import history_app
from coding.history.fixtures import example_store
from hybrid.api import create_app

def endpoints(app):
    return {(method, route.path) for route in app.routes
            if route.path.startswith("/tasks")
            for method in route.methods}

with TemporaryDirectory() as folder:
    store = example_store(Path(folder) / "routes.db")
    try:
        before = endpoints(create_app(store))
        after = endpoints(history_app(store))
        print(sorted(after - before))
        print(sorted(before - after))
    finally:
        store.engine.dispose()
```

```text
[('GET', '/tasks')]
[]
```

这个结果只证明 FastAPI 路由集合多了一项，旧路由没有从集合里消失。它没有证明旧接口的字段、鉴权和异常处理保持不变，更没有触达 Java 进程。

## 第三步，沿数据来源继续跟踪

第十篇里 `store.get` 的实现沿着 `HybridStore` 的继承关系落到 `production/jobs.py` 的 `Store`。下面只保留查阅所需的代码。

```python [production/jobs.py · 查询详情的关键条件]
select(jobs).where(jobs.c.id == uid, jobs.c.owner == owner)
```

这里有两个条件。列表可以去掉“必须等于这笔任务号”，但用户范围必须保留。查询下一页时还需要把同一个范围加到游标锚点的查询上。

接着查 `jobs = Table(...)`、`Store.submit` 和 `Store.save`。前者告诉你有什么列，后两者告诉你列在什么时候写入。`created` 在受理任务时写入，`status` 会随处理进度变化。把可变的状态当作默认排序键会让行在翻页期间移动。

## 交给 AI 的仓库阅读任务

```text [只读分析 · 给出可复核的证据]
从 main_hybrid.py 和 BusinessApplication 开始，追踪一条按任务号查询的请求。
找出 Java 入口、Python 身份来源、任务表、创建时间的写入位置。
按“文件 + 符号 + 证据 + 尚未确认的判断”列出结果。
指出同名旧实现为什么不在当前调用链上。
不要修改文件，不要读取本地凭据和真实业务数据。
```

一份好的回答应当把“事实”和“推断”放在不同列。只说“后端已有分页功能”没有验证价值。要求它给出 HTTP 方法、注册入口和调用的查询函数。若无法提供，就回到运行配置和路由集合查证。

| 断言 | 直接证据 | 仍需验证 |
|---|---|---|
| 第十篇按用户读取详情 | `Store.get` 同时检查 owner 与 id | 新列表和锚点是否也执行过滤 |
| 第十篇可以生成任务号 | `Store.submit` 写入 id | 时间相同的两行用哪个字段打破并列 |
| 本篇增加了 GET 列表 | 上方脚本的集合差 | Java 是否真的把参数转到这一端 |
| Java 端没有负责排序 | 本篇 `HistoryController.list` 只转发 | 上游结果是否具有稳定顺序 |

::: details 为什么搜到了数据库表也不能立即开始改？
同一张任务表被多个教程阶段复用。若在共享的查询方法里顺手改动排序、鉴权或返回结构，其他章节的行为也可能变化。需要识别所有调用方，并决定新查询写在独立模块还是共享存储层。
:::

::: details 如果项目有数百个模块，如何控制阅读成本？
以一次可观察的请求为起点，沿实际启动配置、路由、业务逻辑和最终存储逐层取证。对异步边界再查任务创建与消费。记录已经排除的路径，让下一轮分析从尚未确认的点继续。
:::

## 从请求头追到两条查询

以 Alice 带着游标 04 的请求为例。Java 入口先核对 `X-Demo-Key` 的数量与可识别值，再转发 `demo-a`。Python 的 `history_app` 调用 `agent.api.identity`，得到 `alice`。从这里往下，列表查询和锚点查询使用的都是服务端解析出的身份。

Bob 拥有 04，当前身份查不到锚点，于是 `list_tasks` 抛出 `InvalidCursor`。路由把这个结果映射为 422。即使 Alice 知道完整任务号，身份也不会变成 Bob。

`demo-a` 和 `demo-b` 是公开的课堂开关，只用于演示身份传递。真实系统需要用自己的认证机制确定调用者。

**AI 辅助需求分析与系统设计** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [GitHub 代码搜索语法](https://docs.github.com/en/search-github/github-code-search/understanding-github-code-search-syntax) · [第十篇的调查任务](../hybrid/async) · [技术方案比较](./design)
