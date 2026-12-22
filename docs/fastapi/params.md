# 路径、查询参数和请求体

实现“在某个知识库中按关键字查文档”。把知识库 ID、最多返回条数、复杂筛选条件放到同一个函数中，再看 FastAPI 怎样找到它们。

## 同时接收三类输入

<<< @/../examples/web/f04_params.py [web/f04_params.py]

对应的 HTTP 请求长这样。

```http
POST /libraries/3/search?limit=2 HTTP/1.1
Content-Type: application/json

{"query":"接口","tags":["后端"]}
```

第一次调用的打印结果如下。

```text
{'library': 3, 'limit': 2, 'query': '接口', 'tags': ['后端']}
```

路径中的 `"3"` 和查询串中的 `"2"` 都变成了整数。`**payload.model_dump()` 将模型中的两个字段铺到返回字典的同一层，因此响应没有 `payload` 这个键。第二次只提交关键词，`limit` 变成 10，`tags` 变成空列表。

- `library_id` 与路径模板同名，来自 URL 路径，类似 `@PathVariable`。
- `limit` 在 `Query` 中声明，省略时为 10，类似 `@RequestParam`。`Annotated[int, Query(...)]` 同时保留 Python 类型和框架约束。
- `payload` 的类型是 Pydantic 模型，解析自 JSON 请求体，类似 `@RequestBody`。只有一个普通请求体模型时，直接传字段对象即可。

## 拆开一行带有 Annotated 的参数

先只看 `limit: Annotated[int, Query(ge=1, le=50)] = 10`。从左往右读可以拆出四项。

| 片段 | 谁使用它 | 控制什么 |
|---|---|---|
| `limit` | 框架和函数 | 默认从 URL 中寻找同名键 |
| `int` | 类型检查工具和 FastAPI | 在路由内部拿到整数 |
| `Query(ge=1, le=50)` | FastAPI | 指定来源和闭区间，`ge` 表示 ≥，`le` 表示 ≤ |
| `= 10` | Python 和框架 | 没传时使用 10 |

想观察发生了什么，把以下代码缩进到现有的 `with TestClient(app)` 内。每次只改变一个输入。

```python
for params in [{}, {"limit": "2"}, {"limit": 0}, {"limit": 51}, {"limit": ""}]:
    response = client.post(url, params=params, json={"query": "接口"})
    print(response.request.url, response.status_code, response.json())
```

前两个分别得到 10 和 2。后三个都是 422，错误类型分别对应低于下限、高于上限、无法转换成整数。最后的 `?limit=` 是一个显式提交的空字符串，所以不会使用默认值。

### 请求体为什么不写 payload 这一层

示例只有一个模型请求体，因此 `{"query":"接口"}` 就能匹配。若客户端已经约定了 `{"payload":{"query":"接口"}}`，可以从 `fastapi` 导入 `Body`，将参数改为 `payload: Annotated[Search, Body(embed=True)]`。重新运行后，原先的 JSON 会报缺失，嵌套格式才能通过。改完实验记得还原原始参数。

## 为什么传了参数却说缺失

假如只发送 `client.post(url, params={"query": "接口"})`，关键词会进入 URL，请求体为空。框架依然在请求体里查找 `Search`，结果是 422。读 `detail[0]["loc"]` 的第一项可以区分 `path`、`query` 和 `body`。参数类型允许 `None` 和调用时允许省略是两回事，后者还要看是否有默认值。

`model_dump()` 适合把验证过的对象展开成字典。若已经拿到了 JSON 字符串，传给 `json=` 前先解析，否则服务会收到一个字符串而非对象。

::: details 自测 · 只把 limit 放进 JSON 请求体，能改变返回条数吗？
本例不能。`Search` 没有定义 `limit`，默认会忽略这个额外字段。查询串也没有 `limit` 时，处理函数拿到 10。若希望尽早发现传错位置，可以让请求体模型拒绝额外字段。
:::

## 一次请求有四个输入位置

现在给检索接口加两个需求。只查指定读者可见的库，筛选条件归入 `where`，以后可以再加分类。`web/f04_contract.py` 是另一个独立应用。先看它和上一个应用哪里不兼容。

| 输入 | 初版 `f04_params.py` | 新版 `f04_contract.py` |
|---|---|---|
| 路径中的 3 | `library_id: int` | `library: Annotated[int, Path(gt=0)]` |
| 查询串 | `limit` 可取 1 到 50 | `limit` 可取 1 到 20，两版默认都是 10 |
| 请求头 | 不读取读者名 | 必传 `X-Reader`，绑定到 `x_reader` |
| JSON | `query` 和可省略的 `tags` | `query` 和必填的 `where`，`tags` 移入 `where` |
| 响应 | 回显收到的参数 | 返回命中的标题列表 |

在 PyCharm 把下面两类复制到新的练习文件。先导入 `from typing import Annotated` 和 `from pydantic import BaseModel, ConfigDict, Field`。单独构造 `Search(query="接口", where={})`，在断点展开 `where.tags`，你会看到空列表。

<<< @/../examples/web/f04_contract.py#inputs [web/f04_contract.py]

`where: Filter` 后面没有默认值，所以外层对象不能缺。内层的 `tags` 自己有默认值，所以 `"where": {}` 能通过。`extra="forbid"` 还会拒绝留在外层的旧字段 `tags`。Spring 中把扁平 DTO 改成嵌套 DTO 时，客户端也得一起改。

右键运行 `web/f04_contract.py`，第一行输出 `[{'title': '接口规范'}]`。这次要在 3 号库中，按标题和标签共同筛选，最多取一条。把请求拆开看，空行以上是请求行和头，下面是唯一的消息体。

```http
POST /libraries/3/search?limit=1 HTTP/1.1
Host: testserver
X-Reader: alice
Content-Type: application/json

{"query":"接口","where":{"tags":["后端"]}}
```

<<< @/../examples/web/f04_contract.py#binding [web/f04_contract.py]

`Path` 对应 3，`Query` 对应 1，`Header` 默认把下划线替换成连字符。`criteria` 是唯一的模型体，FastAPI 在这里推断为 Body。请求体直接放 `query` 和 `where`。若显式声明 `criteria: Annotated[Search, Body(embed=True)]` 并从 fastapi 导入 `Body`，就要多包一层 `{"criteria": ...}`。已经上线的客户端需要同步升级。

上面的路由片段省略了存储和输出模型，先把 `load("alice", 3)` 当作读出一条带“后端”标签的《接口规范》。`select_notes` 要求标题包含关键词且所有指定标签都命中。`View` 只允许输出标题。`X-Reader` 是测试客户端设置的教学请求头，真实身份验证见[文档权限](./auth)。

### 同一个客户端为什么突然收到两个错误

先在初版的 `with` 块末尾加一次请求，保留原有 URL。然后把同一行请求放进新版 `verify` 的 `with` 块。先预测两个响应，再看结果。

```python
r = client.post(url, headers={"X-Reader": "alice"}, params={"limit": 30}, json={"query": "接口"})
print(r.status_code, r.json())
```

初版会回显 `limit=30` 和 `tags=[]`。新版在进入 `search` 前返回 422。把 `limit` 改成 20 能解决哪一个错误？如果只把 `where` 写成空数组，会遇到什么？

::: details 查看逐项修复和可重复运行的断言
下方是新版脚本末尾的实验。`TestClient` 的 `headers=` 为这组请求设置共同的读者名。`paths` 排序仅用于稳定比较，不代表服务器按此顺序检查。

<<< @/../examples/web/f04_contract.py#migration [web/f04_contract.py]

```text
422 [['body', 'where'], ['query', 'limit']]
200 [{'title': '接口规范'}]
```

1. `["query", "limit"]` 指向 URL 中的 30，改成 20 后只剩请求体错误。
2. `["body", "where"]` 指向缺少的对象。传入 `[]` 仍会失败。用 `{}` 让内层生成默认空列表，表示不额外筛标签。
3. 把客户端初始化中的 `headers=...` 去掉，修好的请求会在 `["header", "x-reader"]` 失败。只改 JSON 无法补齐请求头。

这次仅修复了请求。成功响应已经改成列表，旧调用方若还用 `r.json()["limit"]` 就会在客户端出错。下一节继续沿 [loc 定位嵌套字段](./constraints)。
:::

### 换成上传请求时

第二个操作把标题和文件合在一个 `multipart/form-data` 请求中。测试客户端用 `data={"title": "草稿"}` 与 `files={"file": ("a.txt", b"API!")}`，自动产生分隔标记。返回的 `41504921` 是前四个字节的十六进制。

::: details 同一请求还想传一个复杂对象，能继续加 json 参数吗？
一份请求体用一种顶层编码。可以约定一个表单字段保存 JSON 字符串，用 `Search.model_validate_json` 解析并把校验错误转成受控的 422，或拆成上传和提交元数据两个接口。直接声明同时接收常规 JSON Body 与文件会让客户端无从按两种编码构造同一个请求体。
:::

## 自己动手

在 PyCharm 调试 `f04_params.py`，在 `return` 处看 `library_id`、`limit` 和 `payload`。再把上面的五组参数放进客户端代码块，比较缺省、空串和越界。

新增可选查询参数 `offset`，最小值为 0。测试传 -1 时，确认错误来自 query。

::: details 展开参考解法与验收结果
在函数末尾加入 `offset: Annotated[int, Query(ge=0)] = 0`，响应中增加 `"offset": offset`。发送 `client.post(url, params={"offset": -1}, json={"query": "接口"})`，错误路径应是 `["query", "offset"]`。
:::

延伸阅读 · [请求体](https://fastapi.tiangolo.com/zh/tutorial/body/) · [查询参数校验](https://fastapi.tiangolo.com/zh/tutorial/query-params-str-validations/) · [嵌套模型](https://fastapi.tiangolo.com/tutorial/body-nested-models/) · [请求头映射](https://fastapi.tiangolo.com/tutorial/header-params/)
