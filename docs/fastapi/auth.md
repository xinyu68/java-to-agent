# 身份认证与文档权限

小王能查自己的文档。把 URL 里的编号改成小李的，接口应该怎么办？第一步识别调用者，第二步判断这个调用者能否访问目标记录。两次判断的位置和返回码不同。

## 用两张教学令牌测试边界

`HTTPBearer` 负责读取 `Authorization: Bearer ...` 头。设置 `auto_error=False` 后，缺少凭据时可以由我们统一处理。这里的固定字符串只是可复现的课堂身份，拿到示例就能看到它们。公开服务需要由受信任的认证系统签发和验证凭据。

`HTTPAuthorizationCredentials` 表示拆出的认证方式和凭据。`Depends(bearer)` 先执行解析，`auth.credentials` 是 Bearer 后面的文本，`current_user` 再去教学映射表里找出读者。`None` 覆盖了未提供凭据的情况。`records` 的键是一对值，左边是从令牌确定的用户，右边才是路径里的文档编号。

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

::: details Alice 请求 /documents/8 和 Bob 请求 /documents/7，单看状态码能区分原因吗？
不能。两个键都查不到，均返回 404。区分调用者和查询范围需要在服务内部查看受控的诊断信息，客户端无须知道其他人的记录是否存在。
:::

## 加入租户和角色，分开检查三件事

把教学令牌背后的主体扩展为 `(tenant, user, roles)`。认证负责产生可信主体，授权负责判断能做什么，查询还得约束能操作哪条数据。以下用例假定只有拥有 `editor` 角色的人能改**自己**的文档，且 7 号只存在于 A 租户的 Alice 名下。

| 更新 7 号的请求 | 预期 | 在哪一步停止 |
|---|---|---|
| 无凭据 | 401 | 返回 Bearer 挑战 |
| A 的 Alice，只有 reader | 403 | 缺少编辑权限 |
| B 的 Alice，有 editor | 404 | 租户不匹配 |
| A 的 Bob，有 editor | 404 | 所有者不匹配 |
| A 的 Alice，有 editor | 204 | 更新成功，空响应体 |

实际写入时把资源边界也放进更新语句。`tenant` 和 `user` 来自验证过的上下文，`id` 和 `title` 来自经过校验的请求。

```sql
UPDATE docs SET title = :title
WHERE tenant_id = :tenant AND owner = :user AND id = :id
```

## 从一条读取改成可验证的更新

现在给 `PATCH /documents/7` 发送 `{"title":"新标题"}`。教学令牌换了一组。这次身份对象 `Actor` 同时带着租户、用户和角色。`a-read` 与 `a-write` 属于同一个人，权限不同。`b-write` 则是另一租户的同名用户。

| 教学凭据 | 可编辑吗 | 能定位到旧记录吗 | PATCH 后由 A 的 Alice 重读 |
| --- | --- | --- | --- |
| 缺失 | 身份不明 | 不查询 | 旧标题 |
| `a-read` | 否 | 不查询 | 旧标题 |
| `b-write` | 是 | 键为 `("B","alice",7)`，没有这一行 | 旧标题 |
| `bob-write` | 是 | 键为 `("A","bob",7)`，没有这一行 | 旧标题 |
| `a-write` | 是 | 键为 `("A","alice",7)` | 新标题 |

为什么要重读？即使接口先写了新值，再错误地返回 403，光看状态也会以为拒绝成功。这里每次请求后都重新以原属主身份读一遍。

`visible_key` 先检查记录是否存在。若跳过这一步直接执行字典赋值，就可能给不存在的键创建一条新记录。`Rename` 只接受标题，拒绝额外的 `tenant` 和 `owner`，也拒绝清理空白后的空标题。

::: details 单文件实现 · 五次请求与每次写入后的读取

`User` 是 `Annotated[Actor, Depends(current_user)]` 的类型别名。路由的 `actor: User` 表示每次从依赖获得一个已识别的身份。成功更新使用 204，响应不带正文，所以程序检查 `reply.content`，不会再调用 `json()`。

<<< @/../examples/web/f18_ownership.py [web/f18_ownership.py]

```text
无凭据 401 旧标题
a-read 403 旧标题
b-write 404 旧标题
bob-write 404 旧标题
a-write 204 新标题
```

这是另一份独立应用，不与开头的 `demo-a`、`demo-b` 共用数据。即使 `a-write` 有资格编辑，空白标题也会在进入赋值逻辑前得到 422。
:::

## 两条记录编号相同，应该显示哪一篇

`docs:v1:alice:7` 这样的缓存键会让两个租户中同名用户的文档相互覆盖。下面只取出数据库查询需要的三个条件。键的前两项必须由服务端根据当前可信身份生成。

```python
docs = {
    ("A", "alice", 7): "A 的笔记",
    ("B", "alice", 7): "B 的笔记",
    ("A", "bob", 7): "Bob 的笔记",
}

for tenant, owner in [("A", "alice"), ("B", "alice"), ("A", "bob"), ("B", "bob")]:
    key = (tenant, owner, 7)
    print(key, docs.get(key, "不可见"))
```

```text
('A', 'alice', 7) A 的笔记
('B', 'alice', 7) B 的笔记
('A', 'bob', 7) Bob 的笔记
('B', 'bob', 7) 不可见
```

三个成功响应的状态码都可以是 200，记录却不同。搜索、下载、缓存和后台任务都要遵守同一份可见范围。支持切换租户时，服务端也需要先确认操作者属于所选租户。

## 哪些规则能带到下一章

本章做的是个人文档。A 租户的 Bob 有编辑资格，也不能读取 Alice 的 7 号文档。[下一章](./oauth)采用另一种业务规则，文档属于租户，蓝队编辑服务写入后蓝队查询服务可以共享。切换业务时，先写出允许读取的主体，再决定缓存键和查询条件是否还需要 `owner`。两种场景都要在服务端核实身份和操作权限。

延伸阅读 · [FastAPI 安全工具](https://fastapi.tiangolo.com/reference/security/)
