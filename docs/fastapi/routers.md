# APIRouter 与业务分层

项目只有两个接口时，所有内容堆在 `main.py` 里还能管理。接下来要加入文档、查询、下载三个方向，先让路径和业务逻辑各有位置。

## 先认识一条调用链

```text [调用顺序]
应用 app → 路由 router → 业务 filter_titles → 数据集合
```

<<< @/../examples/web/f09_routers.py [web/f09_routers.py]

```text
['API 指南']
```

沿着 `GET /v1/documents/search?q=api` 从外向内读。应用加上 `/v1`，路由组加上 `/documents`，函数注册 `/search`。查询参数 `q` 绑定为 `"api"`。两边都经 `casefold` 处理后，第一条能匹配，第二条被过滤。返回时保留原来的大小写。

`APIRouter(prefix="/documents")` 把同一资源的路由组织到一起。`include_router(..., prefix="/v1")` 再加 API 版本。最终地址由应用前缀、资源前缀和操作路径拼接而成。`tags` 只用于文档分组，不会改变 URL。

## 拆成多文件时如何决定方向

- `main.py` 只组装应用和启动入口。
- `routes.py` 负责请求参数、调用服务和映射响应。
- `service.py` 接受业务值，返回结果或抛领域异常。这里的 `filter_titles` 可以直接写单元测试。
- `repository.py` 在确实需要隔离 SQL 细节时再引入。简单查询不必为每张表复制一套 Java 接口和实现类。

先声明路由，再调用 `include_router`。如果文件互相导入，检查路由模块是否又去导入了顶层 `app`。只在路由模块导出 `router` 就能解除这种依赖。

## 把 404、422 和空列表区分开

| 请求 | 结果 | 先检查哪里 |
|---|---|---|
| `GET /documents/search?q=api` | 404 | 应用挂载的版本前缀 |
| `GET /v1/documents/search` | 422 | 必填的查询参数 `q` |
| `GET /v1/documents/search?q=SQL` | 200，`[]` | 数据和过滤条件 |

最后一种可以直接验证 `filter_titles(["API 指南", "日志"], "SQL")`。这样能把匹配逻辑和路由配置分开排查。

::: details 自测 · 只改 tags 中的“文档”为“检索”，客户端路径要跟着改吗？
不用。标签只影响接口文档的归类。要改路径，应找 `include_router`、`APIRouter` 和装饰器上的三段路径。
:::

## 把一次检索拆成可独立验证的职责

打开 `web/f04_contract.py`。本实验把各层放在同一个文件，先练习改变一项规则时该碰哪些函数。

<<< @/../examples/web/f04_contract.py#core [web/f04_contract.py]

- 路由负责从路径、请求头和 JSON 取得参数，把 `Search` 这个输入 DTO 交给业务。实验中的 `X-Reader` 只模拟身份。
- `load(owner, library)` 充当小型仓储，先限定读者和库。实际 SQL 也应带这两个条件。`Note` 是内部对象，存放业务需要的完整信息。
- `select_notes` 负责标题命中且标签全部满足的规则。路由负责切出指定数量，并通过输出 DTO `View` 对外隐藏批注。

::: details 不启动 Web 服务，怎样验证“所有标签”被误改成了“任一标签”？
在文件里临时加入下面的断言。`前端` 不存在，即使 `后端` 命中也不能返回记录。

```python
criteria = Search(query="接口", where={"tags": ["后端", "前端"]})
assert select_notes(load("alice", 3), criteria) == []
```

这是针对业务规则的用例。路由前缀是否正确仍要发 HTTP 请求检查。数据量变大时将过滤和分页下推到仓储的 SQL 中，保留同一组输入输出用例，避免先取一页再过滤导致页面不满。
:::

## 从空目录写出创建与查询

前两个例子只查固定数据。现在加上写入，用两个请求检验分层是否真的有效。请先给自己留一个不看答案的尝试机会。新应用不挂 `/v1`，也不沿用上例的搜索路径。

| 输入，默认带 `X-Reader: alice` | 预期 |
|---|---|
| `POST /documents`，正文 `{"title":" A "}` | 201，`{"id":1,"title":"A"}` |
| `GET /documents/1` | 200，同样两个字段 |
| 查 8 号，或换 Bob 查 1 号 | 404，均不可见 |
| 查 `/documents/oops` | 422，路径变量不能转成整数 |
| 提交空白标题 | 422，下一份有效文档应拿到 2 号 |

在 PyCharm 已安装本篇依赖的项目中新建一个练习目录。右键目录新建 **Python Package**，命名为 `f09_documents`。入口文件和包并列。若从下载包开始，下面这些文件已经在 `web` 目录里，可以在另一个空目录从头写，再用它们核对。

```text [练习目录]
f09_run.py
f09_documents/
    __init__.py
    repository.py
    service.py
    routes.py
```

### 第一步　先让业务测试通过

实现 `MemoryStore.insert(owner, title)` 和 `get(owner, number)`。编号从 1 递增，文档保留 `id`、`title`、`owner`。用 `(owner, number)` 当键，每次查询都要提供读者。让 `service.create` 负责去除首尾空白和拒绝空标题，`service.find` 负责把查不到的 `None` 变成领域异常。

在 `f09_run.py` 先写这个验收。运行时无需端口，还不需要导入 FastAPI。

```python [f09_run.py]
from f09_documents import service
from f09_documents.repository import MemoryStore

store = MemoryStore()
doc = service.create(store, "alice", " A ")
assert (doc.id, doc.title) == (1, "A")
assert service.find(store, "alice", doc.id) == doc
assert store.get("bob", doc.id) is None
```

::: details 对照仓储与业务函数
<<< @/../examples/web/f09_documents/repository.py [f09_documents/repository.py]

`next(self.numbers)` 每次取出下一个整数。`MemoryStore` 的实例寿命决定了这些编号和数据能保留多久。只创建一次供同一个应用里的请求共享。

<<< @/../examples/web/f09_documents/service.py [f09_documents/service.py]

`from .repository` 里的点表示当前包。右键运行包外的 `f09_run.py`，让 Python 按包导入业务模块。直接运行 `service.py` 会丢失这层包关系。
:::

### 第二步　把 HTTP 输入放到路由边界

路由有两种输入。`store` 在组装应用时确定，两个接口必须共享。`owner` 要到每次请求才知道，沿用[上一章的依赖](./depends)。在新应用中，读者名只是用于演示的请求头，不能用来验证真实身份。

先实现 `build_router(store)`。它创建一个 `APIRouter(prefix="/documents")`，注册路径 `""` 和 `"/{document_id}"` 后返回这个路由组。两个内部函数用闭包引用同一个仓储。`Draft` 只接收标题，`View` 只公开编号和标题。给创建接口指定 201，并把领域异常翻译成 HTTP 错误。

::: details 对照两个接口的完整实现
<<< @/../examples/web/f09_documents/routes.py [f09_documents/routes.py]

`Reader` 是类型别名。两处 `owner: Reader` 都相当于 `owner: Annotated[str, Depends(reader)]`。`reader` 每次从头部取值，用户不能在 JSON 中改写 `owner`。`response_model=View` 还会过滤内部的 `owner`。
:::

### 第三步　只在入口组装，连续发送两个请求

把 `f09_run.py` 换成使用 `TestClient` 的版本。注意创建和查询要用**同一个应用**。从创建响应中取 `id` 拼到 URL 上，避免刚好在空库中猜对编号。用 `GET /documents/8` 和 `GET /documents/oops` 验证哪一种会进入 `service.find`。

::: details 对照组装、断言和实际输出
<<< @/../examples/web/f09_run.py [web/f09_run.py]

```text
201 {'id': 1, 'title': 'A'}
200 {'id': 1, 'title': 'A'}
```

查 8 会走到 `find` 然后抛出 `MissingDocument`。传 `oops` 时路径校验失败，路由函数还没调用。在 PyCharm 的 `MemoryStore.insert` 和 `get` 里观察 `id(self)`，正常创建和查询看到的是同一个实例。
:::

::: details 故障实验 · 创建返回 201，紧接着查询为什么是 404？
在 `detail` 中临时把 `service.find(store, owner, document_id)` 改成 `service.find(MemoryStore(), owner, document_id)`。GET 拿到一份空仓储，断点里 `self.rows` 是空字典。换回共享实例后恢复正常。如果两次请求共享同一实例，再查 `owner` 和编号有没有变化。

内存版本只用来练组装。进程重启会清空数据，不同进程也不会自动共享。换数据库时保留上面的 HTTP 验收，再补一条重开后仍能查询的用例，见[接口测试](./testing)。
:::

## 自己动手

在 PyCharm 运行 `f09_routers.py`，用三个 URL 各发一次请求，先打印状态码和响应，再决定哪些情况应该在 `filter_titles` 处停下。

增加 `GET /v1/documents/count`，返回 2。把列表提成供两个接口读的同一个数据源。

::: details 展开参考解法与验收结果
先定义 `titles = ["API 指南", "日志"]`，查询函数改用它。然后在 `include_router` 之前写出以下函数。

```python
@router.get("/count")
def count():
    return {"total": len(titles)}
```

测试 `client.get("/v1/documents/count").json()["total"] == 2`。
:::

延伸阅读 · [大型应用的多文件结构](https://fastapi.tiangolo.com/zh/tutorial/bigger-applications/)
