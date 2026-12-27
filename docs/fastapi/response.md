# 响应模型与字段过滤

文档表里有编号、标题和内部备注。列表接口只承诺给读者看编号和标题。如果函数把三个字段都返回了，谁能保证最后一个字段不会跟着发出去？

## 输出也经过模型

在 `@app.get` 里写 `response_model=DocumentView`，表示正常响应应当符合 `DocumentView` 的结构。这个类有两个字段。FastAPI 在函数返回之后，用它校验输出、选择允许的字段并生成接口描述。可以把它理解成对外的响应 VO。

<<< @/../examples/web/f06_response.py [web/f06_response.py]

```text
{'id': 7, 'title': '规范'}
```

| 位置 | 数据 |
|---|---|
| 直接调用 `document()` 得到的 Python 字典 | `{"id": 7, "title": "规范", "internal_note": "待复核"}` |
| 通过 HTTP 返回的 JSON 正文 | `{"id":7,"title":"规范"}` |
| 测试客户端解析后的字典 | `{'id': 7, 'title': '规范'}` |

这解释了为什么在函数里看到的值和浏览器看到的不一样。测试“不会泄露内部备注”时，应该比较客户端收到的全部字段。只检查 `title` 的值，无法发现多返回了一项。

## 两类错误的责任方不同

`id` 是必填字段。如果服务忘记返回它，用户再改请求也无济于事。下面同时观察客户端和服务端分别看到的错误。

`TestClient` 默认把服务内部异常重新抛给测试程序，方便查原因。`raise_server_exceptions=False` 让测试程序像外部调用方一样读取 500 响应。

```python
from fastapi import FastAPI
from fastapi.exceptions import ResponseValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel


class DocumentView(BaseModel):
    id: int
    title: str


app = FastAPI()


@app.get("/documents/{doc_id}", response_model=DocumentView)
def document(doc_id: int):
    return {"title": "规范"}


with TestClient(app) as client:
    print("请求编号有误", client.get("/documents/oops").status_code)
    try:
        client.get("/documents/7")
    except ResponseValidationError as error:
        issue = error.errors()[0]
        print(issue["loc"], issue["type"])

with TestClient(app, raise_server_exceptions=False) as client:
    response = client.get("/documents/7")
    print(response.status_code, response.text)
```

```text
请求编号有误 422
('response', 'id') missing
500 Internal Server Error
```

第一条请求没有进入函数。后两次都使用合法编号，执行完函数才发现输出缺少 `id`。`response` 指向响应侧。默认错误正文是普通文本，直接调用 `.json()` 又会产生解析错误，容易掩盖最初的失败。

## 可选摘要要返回 null 还是省略

模型中 `summary: str | None = None` 允许省略和空值。若约定没有摘要时连键都不发，路由还需要 `response_model_exclude_none=True`。下面同时查看两次响应和接口描述中声明的字段。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel


class View(BaseModel):
    id: int
    summary: str | None = None


app = FastAPI()


@app.get("/notes/{key}", response_model=View, response_model_exclude_none=True)
def read(key: int):
    return {"id": key, "summary": "内容" if key == 2 else None, "owner": "alice"}


with TestClient(app) as client:
    print(client.get("/notes/1").json())
    print(client.get("/notes/2").json())
    schema = client.get("/openapi.json").json()["components"]["schemas"]["View"]
    print(sorted(schema["properties"]))
```

```text
{'id': 1}
{'id': 2, 'summary': '内容'}
['id', 'summary']
```

`owner` 从未在对外模型里声明。`summary` 在模型里有定义，但只有第二次有内容。客户端需要兼容键不存在的情况。若前端契约要求显式返回 `null`，就要保留空值。

## 同时检查真实 JSON 和接口文档

[搜索接口](./params)的 `web/f04_contract.py` 还有一层变化。数据源返回多个带属性的对象，其中包含 `title`、`tags`、`owner` 和 `note`。它的 `View` 只声明标题，`ConfigDict(from_attributes=True)` 允许从对象属性读取数据。`response_model=list[View]` 表示每一项都要经过这个模型。

数据有“未公开批注”，响应却只有 `[{"title":"接口规范"}]`。脚本同时核对实际 JSON 和 `/openapi.json` 中的 200 响应，确认它声明的是一个项目类型指向 `View` 的数组。

还有两个边界需要分清。

- 直接返回已经构造好的 `JSONResponse`，FastAPI 会沿用这个响应，常规的模型过滤不会再执行。若确需自定义响应，可先用 `View.model_validate(doc).model_dump(mode="json")` 得到允许发布的内容。
- 字段过滤决定一条记录对外有哪些字段。能不能看到这条记录，还要在[访问控制](./auth)里根据身份和查询条件判断。

下一章继续看[怎样给业务异常选择状态码和稳定的错误体](./exceptions)。

延伸查阅 · [FastAPI 响应模型](https://fastapi.tiangolo.com/tutorial/response-model/) · [直接返回 Response](https://fastapi.tiangolo.com/advanced/response-directly/)
