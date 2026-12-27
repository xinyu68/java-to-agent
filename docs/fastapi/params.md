# 路径、查询参数和请求体

前面用 `/documents/7` 取一份文档。现在要在 3 号知识库里搜索“接口”，只看带“后端”标签的内容，最多返回两条。客户端发出的是这样一条请求。

```http
POST /libraries/3/search?limit=2 HTTP/1.1
Host: testserver
Content-Type: application/json

{"query":"接口","tags":["后端"]}
```

## 同时接收三类输入

把请求里能变化的三个地方和函数参数对齐，就容易看懂下面的签名。

| 请求中的位置 | 传入的值 | 函数如何接收 | Spring MVC 中的相近概念 |
| --- | --- | --- | --- |
| 路径里的 `3` | 要查哪个库 | `library_id: int`，名字与花括号一致 | `@PathVariable` |
| 问号后的 `limit=2` | 最多几条 | `limit`，用 `Query` 声明 | `@RequestParam` |
| 空行后的 JSON | 关键词和标签 | `payload: Search`，一个 [Pydantic 模型](../engineering/models) | `@RequestBody` |

## 拆开一行带有 Annotated 的参数

先看最长的 `limit: Annotated[int, Query(ge=1, le=50)] = 10`。`Annotated` 用来给类型附加说明。第一个位置是类型 `int`，第二个位置写给 FastAPI 看。`Query` 表示从查询串读取，`ge=1` 表示大于或等于 1，`le=50` 表示小于或等于 50。最后的 `= 10` 是省略时的默认值。

请求体中的 `query` 没有默认值，必须提供。`tags` 用 `Field(default_factory=list)`，没传时会新建一个空列表。先让接口原样回显收到的值，方便看清哪些转换已经发生。返回字典里的 `**` 把另一个字典的键值放到同一层。

<<< @/../examples/web/f04_params.py [web/f04_params.py]

```text
{'library': 3, 'limit': 2, 'query': '接口', 'tags': ['后端']}
```

`client.post` 中，`params=` 负责 URL 问号后的部分，`json=` 负责正文。路径里的 `"3"` 和查询串里的 `"2"` 都变成了整数。最后一行断言只传了关键词，条数回到 10。

## 省略、空字符串、零，有什么不同

下面只保留分页部分。`offset` 是跳过的记录数，允许从 0 开始。列表里的每个字典代表一条请求。`detail` 中每个错误都有一个 `loc` 指出来源和字段名，`type` 说明哪条规则没有通过。

```python
from typing import Annotated

from fastapi import FastAPI, Query
from fastapi.testclient import TestClient

app = FastAPI()


@app.get("/documents")
def page(
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return [limit, offset]


cases = [{}, {"limit": "2"}, {"limit": 0}, {"limit": 51}, {"limit": ""}, {"offset": -1}]
with TestClient(app) as client:
    for params in cases:
        response = client.get("/documents", params=params)
        if response.status_code == 200:
            print(params, response.json())
        else:
            issue = response.json()["detail"][0]
            print(params, response.status_code, issue["loc"], issue["type"])
```

```text
{} [10, 0]
{'limit': '2'} [2, 0]
{'limit': 0} 422 ['query', 'limit'] greater_than_equal
{'limit': 51} 422 ['query', 'limit'] less_than_equal
{'limit': ''} 422 ['query', 'limit'] int_parsing
{'offset': -1} 422 ['query', 'offset'] greater_than_equal
```

`?limit=` 已经传入了一个值，只不过它是空字符串。解析时会尝试把它转成整数，因此不会使用默认值。和 `None` 一样，允许某种值与允许省略是两件事。

### 请求体为什么不写 payload 这一层

函数参数名 `payload` 只是服务端给整个对象起的名字。只有一个普通模型请求体时，默认直接读正文里的字段。如果客户端约定多包一层，可以使用 `Body(embed=True)`。下面是同一数据的两种独立接口。

```python
from typing import Annotated

from fastapi import Body, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel


class Search(BaseModel):
    query: str


app = FastAPI()


@app.post("/direct")
def direct(payload: Search):
    return payload.query


@app.post("/wrapped")
def wrapped(payload: Annotated[Search, Body(embed=True)]):
    return payload.query


with TestClient(app) as client:
    for url in ["/direct", "/wrapped"]:
        for data in [{"query": "接口"}, {"payload": {"query": "接口"}}]:
            print(url, data, client.post(url, json=data).status_code)
```

```text
/direct {'query': '接口'} 200
/direct {'payload': {'query': '接口'}} 422
/wrapped {'query': '接口'} 422
/wrapped {'payload': {'query': '接口'}} 200
```

## 为什么传了参数却说缺失

开头的检索接口如果只收到 `?query=接口`，请求体却为空，框架仍会报告缺少正文。反过来，把 `limit` 放进 JSON，查询串里却没有它，初版会用默认值 10。因为这个 `Search` 默认忽略未知字段，正文里的 `limit` 没有被当成分页参数。

另一个常见错误是把已经编码好的 JSON 字符串再传给 `json=`。客户端会把整段文字当成一个字符串编码。需要发送对象时，直接传字典，或者把已有 JSON 文本解析成字典后再传。

## 一次请求有四个输入位置

第二版增加读者名，并把筛选条件收进 `where`。下面是 `web/f04_contract.py` 的完整请求。教学示例用 `X-Reader` 说明请求头绑定，真实系统不能用客户端自报的名字证明身份。

```http
POST /libraries/3/search?limit=1 HTTP/1.1
Host: testserver
X-Reader: alice
Content-Type: application/json

{"query":"接口","where":{"tags":["后端"]}}
```

| 位置 | 初版 | 第二版 |
| --- | --- | --- |
| 路径中的 3 | 整数 | `Path(gt=0)` 要求正整数 |
| 查询串 | `limit` 可以取 1 到 50 | 1 到 20，省略仍为 10 |
| 请求头 | 不读取 | 使用 `Header()`，默认把参数名 `x_reader` 的下划线换成连字符，读取 `X-Reader` |
| JSON | `query` 加可省略的 `tags` | `query` 和 `where` 必填，标签移到 `where.tags` |
| 成功响应 | 回显参数字典 | 只返回命中的标题列表 |

`alice` 能看到 3 号库里的《接口规范》。它包含“接口”，标签中也有“后端”，所以这次返回 `[{"title":"接口规范"}]`。现在把相同的旧请求分别送给两个版本，才能看出有些客户端升级后为什么失败。

| 同样带 `X-Reader: alice` | 初版 | 第二版 |
| --- | --- | --- |
| `limit=30`，正文 `{"query":"接口"}` | 200 | 422，`["query","limit"]` 超过上限，`["body","where"]` 缺失 |
| `limit=20`，正文仍只有关键词 | 200 | 422，仍缺 `where` |
| `limit=20`，正文 `{"query":"接口","where":{}}` | 200，默认忽略额外字段 | 200，空对象里的标签使用默认列表 |

::: details 工程对照 · 两层请求模型怎样表达“外层必传，内层可选”

以下是 `web/f04_contract.py` 的输入模型节选。`Filter` 是筛选条件。`ConfigDict(extra="forbid")` 会拒绝没有声明的字段，避免旧版的 `tags` 还留在外层。列表中 `Annotated` 约束每个标签至少一个字符。

<<< @/../examples/web/f04_contract.py#inputs [web/f04_contract.py]

`where: Filter` 没默认值，所以空对象 `{}` 和整个字段缺失的结果不同。配套工程同时包含搜索、上传预览、接口描述与升级前后结果比对。上传用 `multipart/form-data`，客户端将 `data` 与 `files` 合并为同一份表单正文。若要同行传复杂参数，可约定表单字段里放 JSON 文本，再按模型解析，详见[文件上传](./upload)。
:::

下一章专门看 [422 校验错误](./constraints)，包括一个请求同时错两个地方时，该怎样定位。

延伸查阅 · [请求体](https://fastapi.tiangolo.com/zh/tutorial/body/) · [查询参数约束](https://fastapi.tiangolo.com/zh/tutorial/query-params-str-validations/) · [嵌套模型](https://fastapi.tiangolo.com/tutorial/body-nested-models/) · [请求头映射](https://fastapi.tiangolo.com/tutorial/header-params/)
