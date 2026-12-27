# HTTPX 请求与超时

搜索文档时，页面总显示“没有结果”。后台却可能遇到三种情况，服务确实返回了空列表，服务返回 503，或者请求一直没等到回应。用一个空列表兜住这三种情况，会让用户以为资料不存在。

这一章从最简单的一次同步请求开始。所有例子都在进程内完成，不访问公网。前两段只需要 [HTTPX 0.28.1](./environment)，校验返回结果时再用前面讲过的 [Pydantic](./models)。

## 先看准备发出的请求

约定搜索服务使用 `POST /search`。页码在地址里，关键词在 JSON 正文里。`httpx.Request` 可以先把请求组装好，光是创建对象还不会发出去。

```python
import json

import httpx

request = httpx.Request(
    "POST",
    "https://demo.invalid/search",
    params={"page": 1},
    json={"query": "接口"},
)
print(request.method, request.url)
print(request.headers["content-type"])
print(json.loads(request.content))
```

```text
POST https://demo.invalid/search?page=1
application/json
{'query': '接口'}
```

`params=` 把字典拼到问号后面，页码出现在 URL 中。`json=` 把另一个字典编码成请求正文，同时设置内容类型。`request.content` 是字节，`json.loads` 把它还原为 Python 字典。这里的 `.invalid` 是示例地址，后面也不会向它建立连接。

## 先用本地替身看一次请求

`httpx.Client` 负责发送请求。它可以保存共同的地址前缀和超时设置。在 `with` 里多次使用同一个客户端，离开时统一释放资源。

为了看清一次调用的来回过程，给客户端安排一个本地接收函数。`httpx.MockTransport(answer)` 会把组装好的请求交给 `answer`。这里传函数本身，等客户端发请求时才调用它。`httpx.Response` 是要还给客户端的响应，包含状态码和正文。

```python
import json

import httpx


def answer(request):
    word = json.loads(request.content)["query"]
    print("收到", request.url.path, request.url.params["page"], word)
    return httpx.Response(200, json={"items": [word]})


with httpx.Client(
    base_url="https://demo.invalid",
    transport=httpx.MockTransport(answer),
    trust_env=False,
) as client:
    response = client.post("/search", params={"page": 1}, json={"query": "接口"})
    print("返回", response.status_code)
    response.raise_for_status()
    print(response.json()["items"])
```

```text
收到 /search 1 接口
返回 200
['接口']
```

执行到 `client.post` 时，当前代码停下来等 `answer` 返回，所以“收到”在“返回”之前。`response.raise_for_status()` 在 2xx 成功状态下允许继续，其他状态会抛出 `HTTPStatusError`。通过后再用 `response.json()` 解码**响应**正文。它和刚才传入的 `json=` 方向相反。

上面只展示一次成功。实际调用方还要确认 `items` 真的是一组字符串。

## 从一个搜索词追到六种结果

下面的 `simulate` 仍然扮演服务。不同搜索词决定它返回哪种响应，`"慢"` 会立即抛出读取超时，模拟一次失败。`search` 是业务真正调用的函数。它把客户端作为参数接进来，所以可以换掉通信方式，保留同一份校验。

`SearchResponse` 只声明了 `items: list[str]`。正常响应里多出的 `page` 按模型默认行为忽略。`ValidationError.errors()` 返回错误列表，第一项里的 `loc` 指出位置，`type` 告诉我们失败的规则。

<<< @/../examples/engineering/e08_httpx.py [engineering/e08_httpx.py]

```text
['接口']
[]
('items',) list_type
('items',) missing
请求超时
状态码 503
```

| 搜索词 | 服务行为 | 代码走到哪里 |
| --- | --- | --- |
| 接口 | 200，`{"items":["接口"],"page":"1"}` | 校验通过，取出列表 |
| 空 | 200，`{"items":[]}` | 唯一一次确认查询成功但没命中 |
| 错型 | 200，`{"items":"接口"}` | `items` 存在，但类型是字符串 |
| 缺键 | 200，`{}` | 对象里找不到 `items` |
| 慢 | 模拟 `ReadTimeout` | `client.post` 抛出异常，拿不到完整响应 |
| 故障 | 503，`{"detail":"暂不可用"}` | 状态检查阻止它进入成功模型 |

`('items',)` 是只有一个元素的元组，末尾的逗号表示它是元组。若省略状态检查，最后一条错误正文也会被当成搜索结果，报出和第四条相同的 `missing`，从日志中就很难看出上游曾经返回 503。

## 同一份坏数据，200 和 503 有什么差别

假设现在第二个搜索结果是 JSON 的 `null`，解码后对应 Python 的 `None`。下面直接构造三个响应，另外还放入一份只有普通文字的成功响应。手工创建响应时传入 `request=`，这样状态检查知道它对应哪条请求。

```python
import httpx
from pydantic import BaseModel, ValidationError


class SearchResponse(BaseModel):
    items: list[str]


request = httpx.Request("POST", "https://demo.invalid/search")
bad = {"items": ["接口", None]}
responses = [
    httpx.Response(200, json=bad, request=request),
    httpx.Response(503, json=bad, request=request),
    httpx.Response(200, text="维护中", request=request),
]

for response in responses:
    try:
        response.raise_for_status()
        data = response.json()
        print(SearchResponse.model_validate(data).items)
    except httpx.HTTPStatusError as error:
        print("状态码", error.response.status_code)
    except ValidationError as error:
        issue = error.errors()[0]
        print(issue["loc"], issue["type"])
    except ValueError:
        print("正文无法按 JSON 解析")
```

```text
('items', 1) string_type
状态码 503
正文无法按 JSON 解析
```

第一个结果里的 1 是从零开始的下标。列表本身没问题，第二项需要字符串。第二个结果的正文完全相同，但在状态检查就停了。第三个结果通过了状态检查，却无法解码成 JSON。

这里把 `ValidationError` 写在 `ValueError` 前面，因为前者也是后者的一种。若颠倒顺序，字段校验失败也会被误报成 JSON 解码失败。大型函数里可以让每个 `try` 只包住它负责的步骤。

## 按三层处理失败

| 层次 | 识别依据 | 适合记录的信息 |
| --- | --- | --- |
| 传输 | `TimeoutException`、`ConnectError` 等请求异常 | 目标服务、操作、失败阶段、耗时 |
| HTTP | `raise_for_status()` 抛出 `HTTPStatusError` | 状态码、请求标识，区分限流、服务故障等 |
| 内容 | JSON 解码失败或模型校验失败 | 内容类型、字段路径、预期类型，避免把整份私有文档打进日志 |

模拟传输适合验证条件分支。它没有真的等上 3 秒，也没有占用一个网络连接。真实的读取超时时，客户端还可能不知道服务器是否已经处理了请求，特别是有写入副作用的接口，不能见到超时就盲目重发。

<a id="相同的请求换成异步客户端"></a>
<a id="在本机制造一次连接池耗尽"></a>

下一章在本机用一条真实连接看[连接池、超时与流式响应](./pool)。已经熟悉协程的读者可以直接查[同一份请求怎样用 AsyncClient 发送](./asyncio#async-client)。后面还有用 [Mock 替身](./mock)把这些分支写成可重复测试的例子。

延伸查阅 · [HTTPX 请求和响应](https://www.python-httpx.org/quickstart/) · [Client](https://www.python-httpx.org/advanced/clients/) · [MockTransport](https://www.python-httpx.org/advanced/transports/) · [异常分类](https://www.python-httpx.org/exceptions/)
