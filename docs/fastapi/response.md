# 响应模型与字段过滤

数据库查回来一整行，包含存储路径、内部备注和所有者。列表界面只承诺返回 ID 和标题。让这个承诺成为能自动检查的接口契约。

## 输出也经过模型

<<< @/../examples/web/f06_response.py [web/f06_response.py]

`response_model=DocumentView` 让 FastAPI 在发送成功响应前验证字段、按模型序列化并生成响应文档。客户端看不到 `internal_note`。这类似在 Java 服务层构造响应 VO。实际设计里可以把创建、更新和详情拆成不同模型，避免一次字段变更影响所有接口。

## 两类错误的责任方不同

调用方发错请求时常见的是 422。如果接口自己漏掉必填的 `id`，则属于服务实现违反响应契约。默认 TestClient 会把这个服务端异常重新抛到测试进程，可以直接查看堆栈。使用 `TestClient(app, raise_server_exceptions=False)` 能检查对外的 500 状态。

直接返回已经构造好的 `Response` 会绕过常规响应模型处理，私有字段仍需你自己控制。字段过滤也不能代替权限判断，查询另一位用户的记录时应该先拒绝访问。

## 复现一次服务端字段缺失

先把原函数的返回值改成 `{"title": "规范"}`，保留 `response_model`，右键运行。第一次会在 `client.get` 这一行抛出 `ResponseValidationError`。在堆栈底部找到 `response` 和 `id`，就能区分“用户没传编号”和“服务漏回编号”。

把脚本最后的 `with` 段临时替换成下面这段，再执行一次。

```python
with TestClient(app, raise_server_exceptions=False) as client:
    response = client.get("/documents/7")
    print(response.status_code, response.text)
    assert response.status_code == 500
```

此时查看 `response.text`。默认的 500 内容可能是纯文本，盲目调用 `response.json()` 会先报 JSON 解析失败，掩盖服务端真正的问题。先修复返回字典，再恢复旧测试，确认输出只有 `id` 和 `title`。

## 自己动手

加一个允许为空的摘要字段，没摘要时要求连键名也不返回。

::: details 展开参考解法与验收结果
在模型中加 `summary: str | None = None`，在路由装饰器加入 `response_model_exclude_none=True`。原断言应继续通过，再给返回字典加上 `"summary": "内容"`，验证新字段出现。注意此选项也会去掉模型中其他值为 None 的字段。
:::

延伸阅读 · [响应模型](https://fastapi.tiangolo.com/zh/tutorial/response-model/)
