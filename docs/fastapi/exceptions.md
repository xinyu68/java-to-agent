# HTTP 错误与统一异常处理

查询编号 8 时，编号本身没问题，数据库里却没有这条记录。调用方需要收到 404，定时任务可能只想记下编号继续处理。查询函数该怎么同时服务这两种调用方？

## 把领域错误变成 HTTP 响应

业务函数只表达“文档不存在”。`MissingDocument` 继承自 `Exception`。`raise MissingDocument(8)` 抛出异常，构造时的参数会保存在 `exc.args` 中，第一项就是文档号。

`@app.exception_handler(MissingDocument)` 向应用登记一个处理器。发生对应异常时，FastAPI 把当前 `Request` 和异常对象传给它。处理器用 `JSONResponse` 指定状态码和正文。这样 `find` 内部完全不必知道 HTTP 的存在。

<<< @/../examples/web/f07_exceptions.py [web/f07_exceptions.py]

```text
404 {'code': 'DOC_MISSING', 'id': 8}
```

`GET /documents/7` 正常返回 200，脚本用断言检查它，所以没有对应的输出。查询 8 时，`find` 抛出异常，`missing` 把它变为 404。脚本中直接调用 `find(8)` 则会得到待捕获的 Python 异常。

## 选状态码先看失败原因

假设业务规定编号必须大于零。`Path(gt=0)` 让 FastAPI 在进入查询函数前就检查这个条件。这里使用框架提供的 `HTTPException` 直接表示找不到记录，和上面集中转换领域异常的效果作对照。

```python
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path
from fastapi.testclient import TestClient

app = FastAPI()
lookups = []


@app.get("/documents/{doc_id}")
def get_document(doc_id: Annotated[int, Path(gt=0)]):
    lookups.append(doc_id)
    if doc_id != 7:
        raise HTTPException(status_code=404, detail="文档不存在")
    return {"id": doc_id}


with TestClient(app) as client:
    for key in ["oops", "0", "8", "7"]:
        print(key, client.get(f"/documents/{key}").status_code)
    print("真正查询过", lookups)
```

```text
oops 422
0 422
8 404
7 200
真正查询过 [8, 7]
```

`oops` 无法转换为整数，0 可以转换但没有通过范围检查。8 只有真正查过才知道不存在。若传入的版本落后于正在编辑的版本，可能是 409 冲突。服务端自己漏掉响应字段则是[上一章的 500](./response)。状态码有助于调用方判断该改参数、重新读取资源，还是上报服务故障。

## 给文档号和请求号各起一个名字

一位读者连续查两次文档 8。需要区分“哪篇文档”和“哪次请求”。开头的 `f07_exceptions.py` 用 `id` 代表文档号，而第一章的 `f01_pipeline.py` 里 `id` 代表本次请求。合并接口前宜消除这种歧义。

| 字段 | 谁提供 | 再查一次文档 8 |
| --- | --- | --- |
| `document_id` | 已通过校验并参与查询的编号 | 仍然是 8 |
| `request_id` | 这次请求经过公共入口时生成 | 产生新值，与这次响应头 `X-Request-ID` 一致 |
| `code` | 按异常类别选择的业务代码 | 仍然查不到时继续是 `DOC_MISSING` |

## 统一错误体，还要保留 HTTP 语义

除了捕获文档不存在，还要接住两种来自框架的错误。`RequestValidationError` 负责请求绑定失败。Starlette 的 `HTTPException` 能覆盖框架生成的 404、405，以及 FastAPI 的同名派生异常。下面是配套 `web/f07_errors.py` 的结果，随机请求号简写为 r1 至 r3，末列显示 `Allow` 响应头。

```text [三次请求的结果，请求号已简写]
404 {'code': 'DOC_MISSING', 'request_id': 'r1', 'document_id': 8} None
422 {'code': 'INVALID_INPUT', 'request_id': 'r2', 'fields': [{'loc': ['path', 'document_id'], 'type': 'int_parsing'}]} None
405 {'code': 'HTTP_ERROR', 'request_id': 'r3'} GET
```

第二行没有文档编号，原因是请求里的 `oops` 根本没有变成整数。最后一行是向只读接口发 POST。即便业务错误体格式统一了，也要保留原始 `Allow: GET`，这样调用方才知道支持哪种方法。401 的 `WWW-Authenticate` 同样不能随意丢掉。

::: details 完整实现 · 在三种错误中保留请求标识

这里提前用了一次[中间件](./middleware)。`call_next` 代表接着处理请求，`await` 等待下游返回响应。调用前把请求号暂存在 `request.state`，返回后把它放进响应头。`failure` 使用 `**extra` 把每种错误才有的字段合入字典。

<<< @/../examples/web/f07_errors.py [web/f07_errors.py]

三次请求都比较了正文和响应头中的请求号。若漏掉 `headers=exc.headers`，405 仍返回相同的状态和正文，末列却会变成 `None`。因此保留头部需要单独检查。

`GET /other` 连路由都找不到，会进入 `HTTP_ERROR`。查文档 8 时已经进入业务函数，才得到 `DOC_MISSING`。这两种 404 常常需要从完全不同的地方开始排查。
:::

这些处理器只覆盖已知失败。意外异常需要在服务内记录脱敏堆栈，避免把请求原文或内部路径送给客户端。若流式响应已经发出了状态和响应头，后续生成失败还需要[流内的错误和完成约定](./sse)。

下一章介绍 [Depends 依赖注入](./depends)，让查询和创建操作共用同一份读者身份。

延伸查阅 · [FastAPI 异常处理器](https://fastapi.tiangolo.com/tutorial/handling-errors/) · [HTTP 405 与 Allow](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.6)
