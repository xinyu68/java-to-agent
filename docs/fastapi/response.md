# 响应模型与字段过滤

数据库查回来一整行，包含存储路径、内部备注和所有者。列表界面只承诺返回 ID 和标题。让这个承诺成为能自动检查的接口契约。

## 输出也经过模型

<<< @/../examples/web/f06_response.py [web/f06_response.py]

```text
{'id': 7, 'title': '规范'}
```

从 `GET /documents/7` 到这行打印，数据经过三种形态。

| 位置 | 数据 |
|---|---|
| 函数刚返回的 Python 字典 | `{"id": 7, "title": "规范", "internal_note": "待复核"}` |
| 在线上传输的 JSON 响应体 | `{"id":7,"title":"规范"}` |
| 测试客户端解析后的字典 | `{'id': 7, 'title': '规范'}` |

在路由函数里打断点能看到内部备注，客户端却读不到。要验证对外承诺，测试必须经过响应处理这一步。

`response_model=DocumentView` 让 FastAPI 在发送成功响应前验证字段、按模型序列化并生成响应文档。客户端看不到 `internal_note`。这类似在 Java 服务层构造响应 VO。实际设计里可以把创建、更新和详情拆成不同模型，避免一次字段变更影响所有接口。

## 两类错误的责任方不同

调用方发错请求时常见的是 422。如果接口自己漏掉必填的 `id`，则属于服务实现违反响应契约。默认 TestClient 会把这个服务端异常重新抛到测试进程，可以直接查看堆栈。使用 `TestClient(app, raise_server_exceptions=False)` 能检查对外的 500 状态。

直接返回已经构造好的 `Response` 会绕过常规响应模型处理，私有字段仍需你自己控制。字段过滤也不能代替权限判断，查询另一位用户的记录时应该先拒绝访问。

## 复现一次服务端字段缺失

假设函数只返回 `{"title": "规范"}`，仍然保留 `response_model`。默认测试客户端会在 `client.get` 这一行抛出 `ResponseValidationError`。在堆栈底部找到 `response` 和 `id`，就能区分“用户没传编号”和“服务漏回编号”。

把脚本最后的 `with` 段临时替换成下面这段，再执行一次。

```python
with TestClient(app, raise_server_exceptions=False) as client:
    response = client.get("/documents/7")
    print(response.status_code, response.text)
    assert response.status_code == 500
```

这个客户端得到的典型输出是 `500 Internal Server Error`。默认的 500 内容可能是纯文本，盲目调用 `response.json()` 会先报 JSON 解析失败，掩盖服务端真正的问题。先修复返回字典，再恢复旧测试，确认输出只有 `id` 和 `title`。

::: details 自测 · 如果在测试里直接断言 document() 的结果没有 internal_note，会通过吗？
不会。普通调用拿到函数原始字典。只有经客户端走完 FastAPI 响应处理后，才适合断言最终字段集合。
:::

## 同时检查真实 JSON 和接口文档

`web/f04_contract.py` 的数据源返回一个领域对象，含 `title`、`tags`、`owner` 和 `note`。对外只发布摘要。

```python
class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    title: str
```

`from_attributes` 允许从对象属性取值。路由的 `response_model=list[View]` 约束每个元素，所以即使内部有“未公开批注”，客户端也只看到 `[{"title":"接口规范"}]`。在 PyCharm 运行脚本，下面最后几行还会验证 OpenAPI 的 200 响应指向同一个模型。

::: details 查看从请求构造到响应契约的完整测试
<<< @/../examples/web/f04_contract.py#verify [web/f04_contract.py]
:::

::: details 如果直接 return JSONResponse(content=...) 会怎样？
[直接返回 Response](https://fastapi.tiangolo.com/advanced/response-directly/) 时，框架会信任你已经完成序列化。即使文档仍写着 View，把包含 `note` 的字典交给 JSONResponse 也会导致它出现在响应里。保留精确的 JSON 断言，检测多返回的字段。确实要自定义响应时先做 `View.model_validate(doc).model_dump(mode="json")`。输出过滤只处理字段，读哪一行仍由权限和查询条件决定。
:::

## 自己动手

在 PyCharm 里用 `f06_response.py` 跑一次原例，再照上面的实验去掉和恢复 `id`。确认错误分支与正常输出都符合推断。

加一个允许为空的摘要字段，没摘要时要求连键名也不返回。

::: details 展开参考解法与验收结果
在模型中加 `summary: str | None = None`，在路由装饰器加入 `response_model_exclude_none=True`。原断言应继续通过，再给返回字典加上 `"summary": "内容"`，验证新字段出现。注意此选项也会去掉模型中其他值为 None 的字段。
:::

延伸阅读 · [响应模型](https://fastapi.tiangolo.com/zh/tutorial/response-model/)
