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

::: details 为什么 POST 到同一地址的 405 仍是默认格式？
注册的两个处理器只接管两类异常。若统一框架生成的 404、405 和业务抛出的 HTTP 错误，注册 `starlette.exceptions.HTTPException` 的处理器，保留原状态及 `exc.headers`，特别是 `Allow` 和 `WWW-Authenticate`。意外异常单独记录脱敏堆栈，对外给通用 500 和追踪编号。别把响应模型校验失败包装成要求客户端修改参数的 422。流已经开始发送时也不能再把状态改成 500。
:::

## 自己动手

在 PyCharm 调试 `f07_exceptions.py`，在 `find` 和 `missing` 各打一个断点，给客户端追加一次 `/documents/oops` 请求。记录三次请求分别会停在哪些地方。

让 `doc_id=0` 在进入业务层之前就失败。检查 0、8、7 对应的三个结果。

::: details 展开参考解法与验收结果
导入 `from fastapi import Path`，把签名改成 `def get_document(doc_id: int = Path(gt=0)):`。三个响应依次是 422、404、200。在 `find` 打断点，第一次请求不会到达它。
:::

延伸阅读 · [错误处理](https://fastapi.tiangolo.com/zh/tutorial/handling-errors/)
