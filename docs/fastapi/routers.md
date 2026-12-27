# APIRouter 与业务分层

项目只有两个接口时，所有内容堆在 `main.py` 里还能管理。接下来要加入文档、查询、下载三个方向，先让路径和业务逻辑各有位置。

## 先认识一条调用链

```text [调用顺序]
应用 app → 路由 router → 业务 filter_titles → 数据集合
```

`APIRouter` 用来收集同一组接口。它像一张小路由表，`prefix` 是本组共用的路径开头。`app.include_router` 把这组接口接到应用上，还可以在外面再加版本前缀。下面的 `casefold()` 会把字符串转成便于忽略大小写比较的形式。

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

## 搜索和数量为什么可以共享一份数据

下面 `titles` 同时供两个接口读取。`q` 没有默认值，搜索时必填。数量接口没有这个参数，因此不带 `q` 也能得到结果。

```python
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

titles = ["API 指南", "日志"]
router = APIRouter(prefix="/documents", tags=["检索"])


@router.get("/search")
def search(q: str):
    return [title for title in titles if q.casefold() in title.casefold()]


@router.get("/count")
def count():
    return {"total": len(titles)}


app = FastAPI()
app.include_router(router, prefix="/v1")

with TestClient(app) as client:
    print(client.get("/v1/documents/search?q=api").json())
    print(client.get("/v1/documents/count").json())
```

```text
['API 指南']
{'total': 2}
```

数量是全部两篇，第一条请求只是返回了一份筛选结果，并没有改掉原列表。`tags` 从“文档”换成“检索”仅改变文档分组。

## 把一次检索拆成可独立验证的职责

回到[前面的检索请求](./params)。下面摘自 `web/f04_contract.py`。`Search` 保存输入，`Note` 是只读数据类，`View` 只给客户端标题。`issubset` 用来检查用户要求的标签能否在文档中全部找到。

<<< @/../examples/web/f04_contract.py#core [web/f04_contract.py]

- 路由负责从路径、请求头和 JSON 取得参数，把 `Search` 这个输入 DTO 交给业务。实验中的 `X-Reader` 只模拟身份。
- `load(owner, library)` 充当小型仓储，先限定读者和库。实际 SQL 也应带这两个条件。`Note` 是内部对象，存放业务需要的完整信息。
- `select_notes` 负责标题命中且标签全部满足的规则。路由负责切出指定数量，并通过输出 DTO `View` 对外隐藏批注。

::: details 不启动 Web 服务，怎样验证“所有标签”被误改成了“任一标签”？
同一份《接口规范》拥有“接口”和“后端”两个标签。三次查询的关键词都为“接口”。只看标签这一步，用集合就能说明差别。

```python
tags = {"接口", "后端"}
for required in [{"后端"}, {"后端", "前端"}, set()]:
    print("全部满足", required.issubset(tags), "至少一个", bool(required & tags))
```

```text
全部满足 True 至少一个 True
全部满足 False 至少一个 True
全部满足 True 至少一个 False
```

第二行只满足了“后端”，按全部满足就不应命中。第三行没有额外筛选条件，因此应放行。

这是针对业务规则的用例。路由前缀是否正确仍要发 HTTP 请求检查。数据量变大时将过滤和分页下推到仓储的 SQL 中，保留同一组输入输出用例，避免先取一页再过滤导致页面不满。
:::

## 从创建到查询，四个文件共用哪一份数据

前两个例子只查固定数据。现在增加写入，先看请求和结果。这个独立应用不挂 `/v1`。

| 输入，默认带 `X-Reader: alice` | 预期 |
|---|---|
| `POST /documents`，正文 `{"title":" A "}` | 201，`{"id":1,"title":"A"}` |
| `GET /documents/1` | 200，同样两个字段 |
| 查 8 号，或换 Bob 查 1 号 | 404，均不可见 |
| 查 `/documents/oops` | 422，路径变量不能转成整数 |
| 提交空白标题 | 422，下一份有效文档应拿到 2 号 |

下面是配套工程 `web` 目录中的一组文件。入口 `f09_run.py` 与普通包 `f09_documents` 同级，`__init__.py` 标记包边界。后面按从存储到调用的顺序展示文件，整组运行只用一个入口。

```text [文件位置]
f09_run.py
f09_documents/
    __init__.py
    repository.py
    service.py
    routes.py
```

### 仓储保存数据，业务函数决定规则

`MemoryStore.insert(owner, title)` 从 1 开始分配编号，用 `(owner, number)` 当键。`service.create` 负责去掉标题两端的空白和拒绝空标题，`service.find` 负责把查不到的 `None` 转成领域异常。两者都能在不启动服务器时使用。

当 `service.create(store, "alice", " A ")` 返回 1 号文档，`store.get("alice", 1)` 能命中，`store.get("bob", 1)` 查的是另一个键，得到 `None`。

::: details 对照仓储与业务函数
<<< @/../examples/web/f09_documents/repository.py [f09_documents/repository.py]

`next(self.numbers)` 每次取出下一个整数。`MemoryStore` 的实例寿命决定了这些编号和数据能保留多久。只创建一次供同一个应用里的请求共享。

<<< @/../examples/web/f09_documents/service.py [f09_documents/service.py]

`from .repository` 里的点表示当前包。右键运行包外的 `f09_run.py`，让 Python 按包导入业务模块。直接运行 `service.py` 会丢失这层包关系。
:::

### 第二步　把 HTTP 输入放到路由边界

路由有两种输入。`store` 在组装应用时确定，两个接口必须共享。`owner` 要到每次请求才知道，沿用[上一章的依赖](./depends)。在新应用中，读者名只是用于演示的请求头，不能用来验证真实身份。

`build_router(store)` 创建一个 `APIRouter(prefix="/documents")`，注册路径 `""` 和 `"/{document_id}"` 后返回这个路由组。两个内部函数用闭包引用同一个仓储。`Draft` 只接收标题，`View` 只公开编号和标题。成功创建返回 201，失败时由路由把领域异常翻译成 HTTP 错误。

::: details 对照两个接口的完整实现
<<< @/../examples/web/f09_documents/routes.py [f09_documents/routes.py]

`Reader` 是类型别名。两处 `owner: Reader` 都相当于 `owner: Annotated[str, Depends(reader)]`。`reader` 每次从头部取值，用户不能在 JSON 中改写 `owner`。`response_model=View` 还会过滤内部的 `owner`。
:::

### 第三步　只在入口组装，连续发送两个请求

`f09_run.py` 只组装一次应用。客户端从创建响应中取出 `id` 拼到查询地址上，这样即使数据库不是空的，查询的也是刚创建的那一篇。

::: details 对照组装、断言和实际输出
<<< @/../examples/web/f09_run.py [web/f09_run.py]

```text
201 {'id': 1, 'title': 'A'}
200 {'id': 1, 'title': 'A'}
```

查 8 会走到 `find` 然后抛出 `MissingDocument`。传 `oops` 时路径校验失败，路由函数还没调用。在 PyCharm 的 `MemoryStore.insert` 和 `get` 里观察 `id(self)`，正常创建和查询看到的是同一个实例。
:::

### 创建成功，为什么下一秒又查不到

假如详情接口调用的是 `service.find(MemoryStore(), owner, document_id)`，每次查询都会创建一个空仓储。POST 写入的那份仓储还在，GET 却从另一份空字典里找。于是 201 后立刻出现 404。两个接口通过闭包引用同一个 `store`，就能消除这个差异。

同一进程共享实例只能解决眼前的问题。换进程、重启时内存数据都不可靠。[接口测试](./testing)会展示关闭应用再打开后，怎样证明文档真的存下来了。

延伸阅读 · [大型应用的多文件结构](https://fastapi.tiangolo.com/zh/tutorial/bigger-applications/)
