# HTTP 错误与统一异常处理

查不到文档时，业务函数知道资源缺失，调用者可能是 HTTP 请求，也可能是批处理。保持业务异常独立，在 HTTP 边界统一翻译它。

## 把领域错误变成 HTTP 响应

<<< @/../examples/web/f07_exceptions.py [web/f07_exceptions.py]

```text
404 {'code': 'DOC_MISSING', 'id': 8}
```

`GET /documents/7` 正常返回 `{"title":"指南"}`，断言通过时没有输出。第二次请求成功把路径中的 8 转成整数，`find(8)` 抛出异常。构造异常时传入的 8 保存在 `exc.args` 元组中，处理器将它取出，组成客户端读到的错误体。

`MissingDocument` 只是 Python 异常。`@app.exception_handler` 注册了一个应用级处理函数，作用类似 Spring 的 `@RestControllerAdvice`。它接收当前请求和异常对象，返回 `JSONResponse`，状态码和字段由处理器明确指定。

再把 8 换成 `oops`。路径仍然匹配，但参数转换失败，`find` 连一次都没有被调用。处理器只接收 `MissingDocument`，所以这次看到的是 422 和框架的校验详情。

## 选状态码先看失败原因

| 场景 | 常用状态 | 客户端动作 |
|---|---|---|
| 路径编号不符合类型 | 422 | 修正输入 |
| 凭据缺失或无效 | 401 | 重新认证 |
| 已认证但无权使用功能 | 403 | 申请权限 |
| 资源不存在 | 404 | 停止查这条记录 |
| 同名键或版本冲突 | 409 | 刷新状态再决定 |
| 上游暂时不可用 | 503 | 结合幂等性决定重试 |

只在一个路由里出现的简单错误可以直接 `raise HTTPException(status_code=404, detail="文档不存在")`。记得使用 `raise`。直接把异常对象当成正常返回值不会进入该异常处理流程。

这个例子只统一了自定义异常。默认参数校验仍然使用 FastAPI 的 `detail` 数组，调用端要按自己的契约分别解析。

::: details 自测 · 在批处理脚本中直接执行 find(8)，能收到带 code 的 JSON 吗？
不能。脚本会收到 `MissingDocument(8)`，可以选择跳过该文件或记录失败。只有经过应用的异常处理器，异常才被转换成 HTTP 响应。
:::

## 统一错误体，还要保留 HTTP 语义

在 PyCharm 运行 `web/f01_pipeline.py`，用 `bad` 和 `8` 分别触发两条失败路径。异常处理器注册在整个应用上，领域异常不需要导入 HTTP 库。请求标识由中间件生成，成功和失败都能用响应头查找本次请求。

<<< @/../examples/web/f01_pipeline.py#errors [web/f01_pipeline.py]

```json
{"code":"INVALID_INPUT","fields":[{"loc":["path","key"],"type":"int_parsing"}],"id":"示例请求号"}
```

`8` 的状态是 404，`code` 变成 `DOC_MISSING`，`fields` 是空列表。测试核对 `id` 与 `X-Request-ID` 一致。这里选取 `loc` 和 `type`，避免把输入中的隐私内容或完整请求体复制到异常响应。公开接口如需长期兼容，还应为常见校验错误建立自己的稳定错误码并同步在 `responses` 中声明模型。

## 给文档号和请求号各起一个名字

假设有人连续两次查 8 号文档，都得到 404。你需要用哪个字段关联同一篇文档？排查第二次请求时又该搜哪个值？

| 脚本 | 错误体中的 `id` | 再查同一文档 |
|---|---|---|
| `f07_exceptions.py` | `exc.args[0]`，文档编号 8 | 仍为 8 |
| `f01_pipeline.py` | `request.state.request_id`，本次请求号 | 重新生成 |

这两个教学脚本独立运行。若把两套格式直接合并，客户端只凭 `id` 无法区分用途。下面为新练习定义统一约定，旧脚本继续保留作对照。

- `request_id` 对应一次请求。同一个值也放进响应头 `X-Request-ID`，便于从日志查到这次失败。
- `document_id` 只在文档编号已通过校验且确实参与查询时返回。对于 `oops`，尚未得到整数，错误体里只需说明哪个字段出了错。
- `POST /documents/7` 命中了只允许 GET 的路径，框架会在进入业务函数前生成 405。统一错误格式时要保留 `Allow`，客户端才能知道可以改用哪种方法。

### 从空文件加上第三个处理器

在 PyCharm 新建 `errors.py`。先复用开头的 `find` 和 `MissingDocument`，把路径变量和形参都换成 `document_id`。然后写出以下三步，最后再对照完整代码。

1. 让每次请求经过一个公共入口。调用 `call_next` 前给 `request.state` 设置请求号，拿到响应后把同一个号写入响应头。这里用到了[中间件](./middleware)。
2. 写一个 `failure` 函数生成共享的 `code` 和 `request_id`，用 `**extra` 接收某一种错误专有的字段。先把路径类型错误和资源缺失分别接上。
3. 只注册前两个处理器时，故意向只读地址 POST，状态为 405，响应仍有原来的 `detail`。再加一个针对 Starlette 的 `HTTPException` 的处理器。FastAPI 的同名异常继承自它，框架路由自身报错也能接住。

::: details 可独立运行的完整实现与输出对照
<<< @/../examples/web/f07_errors.py [web/f07_errors.py]

将每次运行随机生成的请求号缩写成 r1、r2、r3，最后一列是 `Allow` 头。

```text
404 {'code': 'DOC_MISSING', 'request_id': 'r1', 'document_id': 8} None
422 {'code': 'INVALID_INPUT', 'request_id': 'r2', 'fields': [{'loc': ['path', 'document_id'], 'type': 'int_parsing'}]} None
405 {'code': 'HTTP_ERROR', 'request_id': 'r3'} GET
```

把 `headers=exc.headers` 暂时去掉。第三行的状态和 JSON 都不变，末尾却变成 `None`。给客户端加上 `assert "GET" in result.headers["Allow"]` 时要只检查 405 那一条。这也是统一处理 401 时保留 `WWW-Authenticate` 的原因。
:::

::: details 都是 404，为什么还有两种处理器？
`GET /other` 找不到路由，会得到 `HTTP_ERROR`。`GET /documents/8` 找到了路由，查询后没有记录，才会得到 `DOC_MISSING`。在 `find` 上打断点能区分两条路径。

意外异常单独记录脱敏堆栈，对外给通用 500 和追踪编号。示例只处理上述已知失败。别把响应模型校验失败包装成要求客户端修改参数的 422。流已经开始发送时也不能再把状态改成 500。
:::

## 自己动手

在 PyCharm 调试 `f07_exceptions.py`，在 `find` 和 `missing` 各打一个断点，给客户端追加一次 `/documents/oops` 请求。记录三次请求分别会停在哪些地方。

让 `doc_id=0` 在进入业务层之前就失败。检查 0、8、7 对应的三个结果。

::: details 展开参考解法与验收结果
导入 `from fastapi import Path`，把签名改成 `def get_document(doc_id: int = Path(gt=0)):`。三个响应依次是 422、404、200。在 `find` 打断点，第一次请求不会到达它。
:::

延伸阅读 · [FastAPI 的异常处理器](https://fastapi.tiangolo.com/tutorial/handling-errors/) · [HTTP 405 与 Allow](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.6)
