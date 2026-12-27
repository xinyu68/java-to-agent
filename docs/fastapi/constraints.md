# 参数校验与 422 排查

昨天搜索还能用，今天接口返回 422。服务端的查询日志里却没有这一次。原因可能就在请求体里。FastAPI 会先按签名把请求解析成参数，遇到不符合要求的输入，默认直接返回校验错误。

## 从错误定位到责任字段

例如收到下面这条响应，先读 `detail` 中每一项的 `loc` 和 `type`。这里只列出定位需要的部分。

```json
{"detail":[{"loc":["body","limit"],"type":"int_type"}]}
```

`loc` 是从外往里的位置。第一项 `body` 表示请求体，下一项是字段名。`int_type` 说明框架已经找到了这个值，可它的类型不符合要求。这次的 `limit` 放在 JSON 里，和上页放在 URL 中的写法不同。

下面的 `Search` 约定了三件事。

- `str_strip_whitespace=True` 先去掉字符串两端的空白，再用 `min_length=1` 检查剩余长度。因此一个空格也不合格。
- `limit` 的默认值为 10，允许 1 到 50。`strict=True` 表示只接受整数，JSON 字符串 `"5"` 和数字 `5` 会得到不同结果。URL 查询串到达时本来就是文本，不能直接套用这条严格规则。
- `extra="forbid"` 拒绝未知字段，比如拼错的 `limt`。

<<< @/../examples/web/f05_constraints.py [web/f05_constraints.py]

```text
['body', 'query'] missing
['body', 'query'] string_too_short
['body', 'limit'] int_type
200 {'query': 'a', 'limit': 5}
```

| 请求体 | 状态 | 到了哪一步 |
|---|---|---|
| `{}` | 422 | 找不到必填的 `query` |
| `{"query":" "}` | 422 | 清理后长度为 0 |
| `{"query":"a","limit":"5"}` | 422 | 严格整数检查未通过 |
| `{"query":"a","limit":5}` | 200 | 调用 `search`，返回模型 |
| `{"query":" a "}` | 200 | 清理成 `a`，条数取默认值 10 |
| `{"query":"a","limit":null}` | 422 | 显式传了空值，不能使用默认整数 |

前三个请求都到不了 `return payload`，在 PyCharm 调试时也不会在这一行暂停。`['body', 'query']` 中的 `query` 恰好是关键词字段的名字。若错误指向查询串，开头会是 `'query'`。

## 同一条请求有多个错误

只看 `detail[0]` 往往会导致修完一处，下一次又收到 422。下面故意在一条请求里留下空白关键词、字符串条数和拼错的字段。遍历全部错误，只打印位置和类型，避免把用户原文带入日志。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field


class Search(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=1)
    limit: int = Field(default=10, strict=True)


app = FastAPI()


@app.post("/search")
def search(payload: Search):
    return payload


with TestClient(app) as client:
    bad = {"query": " ", "limit": "5", "limt": 5}
    response = client.post("/search", json=bad)
    for issue in response.json()["detail"]:
        print(issue["loc"], issue["type"])
    print(client.post("/search", json={"query": " a "}).json())
```

```text
['body', 'query'] string_too_short
['body', 'limit'] int_type
['body', 'limt'] extra_forbidden
{'query': 'a', 'limit': 10}
```

最后两种错误可以同时存在。拼错的 `limt` 即使值合法，也不能替 `limit` 纠错。使用默认的额外字段策略时，未知字段会被忽略，只传 `limt` 反而容易让客户端误以为分页生效了。

## 嵌套校验失败时，精确定位到第几个标签

上一页的第二版搜索接口中，`where` 必填，里面的 `tags` 默认是空列表。列表元素只要求长度至少为 1。下面是该版本接收 `?limit=0` 时的请求体和整理后的两条错误位置。

```json
{"query":"接口","where":{"tags":["后端",""]}}
```

```text
[['body', 'where', 'tags', 1], ['query', 'limit']]
```

`1` 是从零开始的下标，指第二个标签。另一个错误在查询串的 `limit`。`web/f04_contract.py` 把位置提取出来排序后比较，避免依赖错误返回的先后顺序。

如果规则改为“至少一个非空白标签”，就需要同时管住三个位置。`Tag` 给字符串的规则起了一个名字，`list[Tag]` 将它应用到每个元素上，外层的 `Field(min_length=1)` 检查整个列表的长度。以下程序直接比较模型的结果。

```python
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, ValidationError

Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Filter(BaseModel):
    tags: list[Tag] = Field(min_length=1)


for data in [{}, {"tags": []}, {"tags": [" "]}, {"tags": [" 后端 "]}]:
    try:
        print(Filter.model_validate(data).tags)
    except ValidationError as error:
        issue = error.errors()[0]
        print(issue["loc"], issue["type"])
```

```text
('tags',) missing
('tags',) too_short
('tags', 0) string_too_short
['后端']
```

空数组在列表这一层失败，空白字符串要进入第一个元素才失败。这里直接调用模型，错误位置从 `tags` 开始。通过 HTTP 绑定到 `where` 时，外面还会多出 `body` 和 `where`。子模型中的额外字段策略也要在子模型中声明。

到这里检查的都是请求。如果用户传得没问题，函数返回的字典少了一个必填字段，错误该算在谁头上？下一章看[响应模型与字段过滤](./response)。

延伸查阅 · [FastAPI 请求体中的 Field](https://fastapi.tiangolo.com/zh/tutorial/body-fields/) · [Pydantic 校验错误类型](https://docs.pydantic.dev/latest/errors/validation_errors/)
