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
