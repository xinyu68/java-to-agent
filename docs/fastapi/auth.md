# 身份认证与文档权限

小王能查自己的文档。把 URL 里的编号改成小李的，接口应该怎么办？第一步识别调用者，第二步判断这个调用者能否访问目标记录。两次判断的位置和返回码不同。

## 用两张教学令牌测试边界

`HTTPBearer` 负责读取 `Authorization: Bearer ...` 头。设置 `auto_error=False` 后，缺少凭据时可以由我们统一处理。这里的固定字符串只是可复现的课堂身份，拿到示例就能看到它们。公开服务需要由受信任的认证系统签发和验证凭据。

<<< @/../examples/web/f16_auth.py [web/f16_auth.py]

```text
401
200
404
```

三次都是 `GET /documents/7`，只有请求头不同。沿着 `HTTPBearer → current_user → document` 的顺序读，就能区分谁没通过身份验证、谁没有可见记录。

| Authorization | 依赖解析结果 | 查询和响应 |
|---|---|---|
| 未提交 | 没有凭据 | 不执行查询，401 |
| `Bearer demo-a` | `alice` | 找到 `("alice", 7)`，200 和 `{"title":"私人笔记"}` |
| `Bearer demo-b` | `bob` | 缺少 `("bob", 7)`，404 |

第三次请求中 Bob 的身份验证成功了。接下来他查询自己的记录范围，结果为空。

## 为什么查询键包含 owner

`records.get((owner, doc_id))` 强制同时匹配两个条件。在数据库中对应 `WHERE owner = :owner AND id = :id`。同样的限制也要应用到列表、搜索、下载和删除。否则攻击者即使打不开详情，仍可能从搜索摘要读到别人的内容。

- 缺令牌、无效令牌返回 401，响应头 `WWW-Authenticate: Bearer` 指出认证方式。
- 已识别用户但不能执行某项操作，例如普通用户访问管理页面，通常返回 403。
- 本例对读不到的单篇文档统一返回 404，减少泄露资源是否存在的信息。

后面即使让模型选择工具，调用者身份也应由服务端上下文提供。用户或模型提交的 `owner` 不能充当身份凭据。

::: details 自测 · Alice 请求 /documents/8 和 Bob 请求 /documents/7，单看状态码能区分原因吗？
不能。两个键都查不到，均返回 404。区分调用者和查询范围需要在服务内部查看受控的诊断信息，客户端无须知道其他人的记录是否存在。
:::

## 自己动手

在 PyCharm 运行 `f16_auth.py`，在 `records.get` 所在行打断点。检查只有后两次请求会停下，并核对两次的 `owner`。

给 Bob 增加一份同样为 7 号的文档。修改预期状态，再断言返回标题确实属于 Bob。

::: details 展开参考解法与验收结果
添加 `records["bob", 7] = "Bob 的笔记"`。最后一条状态改成 200 并断言 `result.json()["title"] == "Bob 的笔记"`。只检查状态码看不出返回数据是否越权。
:::

延伸阅读 · [FastAPI 安全工具](https://fastapi.tiangolo.com/reference/security/)
