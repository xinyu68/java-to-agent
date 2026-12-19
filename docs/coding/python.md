# AI 辅助 Python 与 AI 应用开发

调查助手已经接入了 Agent。现在要查询它过去执行的任务，是否应该再次启动模型，让 Agent 从数据库里找出用户的记录？

先列出这次调用需要做的工作。识别用户、验证两个查询参数、读取有序数据、返回三个字段。每一步都能用明确规则完成。把读取放到普通 FastAPI 端点，就能独立测试权限和分页，还可以在模型服务不可用时查看历史。

## 让 AI 为现有应用增加一个能力

```text [开发任务 · FastAPI 列表]
使用原有 HybridStore 和 create_app，单独组装课堂应用，增加 GET /tasks。
查询函数已经能按 owner、limit、cursor 返回列表，不要重复实现 SQL。
请求只允许 limit 与 cursor。用户来自唯一的 X-Demo-Key。
接口层把游标异常映射为 422，其他存储故障不要伪装成空列表。
使用响应模型控制输出。列出一组能绕过 Java 直接测试此接口的反例。
```

这里给了 Agent 一条明确边界。`history_app` 接收已有存储对象，调用 `create_app(store)` 获取应用，然后添加一条路由。这样可以换入临时 SQLite 测试库，也不用把本章代码塞回原来的教学文件。

## 先学会审查“几乎正确”的回答

```python [待审查的候选实现]
@app.get("/tasks")
async def history(owner: str, limit: int = 2, cursor: str | None = None):
    try:
        return list_tasks(store, owner, limit, cursor)
    except Exception:
        return {"items": [], "next_cursor": None}
```

上面的函数短、易懂，也有类型注解。先找出四个会改变系统行为的地方，再展开下面的意见。

::: details 参考审查意见
1. owner 被声明为普通查询参数，调用者可以自行选择数据范围。
2. 单一整数类型没有说明参数上限、字符串格式、是否允许前导零。重复或未知参数也未在入口明确处理。
3. `list_tasks` 使用同步 SQLAlchemy 连接，在 `async def` 中直接调用会占住事件循环。当前方案适合普通 `def`。只有真正采用异步数据库驱动时，才需要一起调整等待方式。
4. 捕获所有异常后返回空列表，混淆了“确实没有任务”“锚点失效”和“数据库不可用”。客户端无法据此选择刷新还是稍后重试。

另外还应限制响应可见字段，避免未来上游查询多返回一列时直接暴露给调用者。
:::

## 真实实现，区分输入、身份与输出

<<< @/../examples/coding/history/api.py

逐段阅读时，先对应你熟悉的 Java 概念。

| Python 写法 | 对照 Java 的理解 | 关键差异 |
|---|---|---|
| `PageQuery` 与 `Query()` | 查询 DTO 绑定与参数约束 | 先按 HTTP 字符串校验，确认通过后才转为整数 |
| `ConfigDict(extra="forbid")` | 请求字段白名单 | 多余键会被拒绝，但相同键出现多次还需读原始参数列表 |
| `Header()` 与 `identity` | 身份取值与业务映射 | 本例读取的是请求头列表，缺失或重复都要拒绝 |
| `response_model=Page` | 对外响应对象 | 响应按模型校验并过滤，字段与内部存储对象分离 |
| `HTTPException` | 交给 Web 层映射的业务失败 | 只把预期的 InvalidCursor 映射为 422 |

`demo-a` 和 `demo-b` 只服务于本地练习。真实调用者不应通过可随意伪造的请求头决定用户归属。接口中的 `status` 记录任务执行状态，不能据此推导订单已经发货或工单已经关闭。

## 在 PyCharm 里验证输出边界

先不打开 Java 和 HTTP 服务。在配套工程根目录新建文件，观察一个含有额外内部字段的字典经过 `Page` 后会留下什么。

```python [check_summary.py]
from coding.history.api import Page

data = {
    "items": [{
        "task_id": "03".zfill(32),
        "created": 200.0,
        "status": "SUCCEEDED",
        "owner": "alice",
        "key": "classroom-only",
        "results": [{"order": "A17"}],
    }],
    "next_cursor": None,
}
page = Page.model_validate(data)
row = page.model_dump()["items"][0]
print(sorted(row))
assert set(row) == {"task_id", "created", "status"}
```

```text
['created', 'status', 'task_id']
```

这里使用了两种处理额外字段的策略。请求多传键时拒绝，帮助调用者尽早发现拼错字段。响应映射时只保留明确声明的值，避免把未知信息发给客户端。敏感数据还需在源头控制。上一章的 SQL 已经只取三列，完整证据不会被读进列表对象。

## 为什么把“只读查询”放在 AI 应用这一章

Agent 执行一次调查，可能要调用多个业务工具、核实规则，甚至等人批准。历史查询面对的是保存下来的任务状态。触发读请求时若再次调用模型，会额外产生等待时间，还可能因规则版本变化而得到与原任务不同的结论。让列表只读保存的事实，重新调查则通过明显的新操作触发。

如果未来想加“用一句话总结本页异常”，可以在用户主动选择后调用只读摘要流程。它需要单独的权限、数据范围、耗时与失败处理。即使摘要失败，历史列表仍能展示。

::: details 自测 · 为什么不能把数据库连接异常也统一转成 422？
422 在本例表示客户端可以修正的输入问题。数据库故障需要在服务端记录并排查。把它改成 422 会误导客户端不断重置游标，甚至掩盖真实的可用性问题。
:::

::: details 面试追问 · 把 SQL 查询包装成 async def 就能提高并发吗？
函数声明不会改变底层驱动。同步连接仍然阻塞所在的执行线程。普通同步路由由 FastAPI 在线程池执行，仍需要根据线程数、连接池和查询延迟控制容量。换异步方案还要验证驱动与整个调用链的行为。
:::

## 自己动手

将 `check_summary.py` 中的 `status` 键删除后再运行。之后在 PyCharm 单独运行 `tests/test_coding_history.py` 中的 `test_invalid_parameters`，比较这两类错误在哪里产生。

::: details 参考解法与验收
缺失 `status` 会触发模型校验异常，定位到 `items.0.status`。这是对外数据缺失，开发者需要修复服务端实现。后一个测试检查调用者提交的不合法参数，值为 0、51、03 或非法游标时应得到 422，重复身份应得到 401。
:::

**AI 辅助日常业务开发** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [FastAPI 查询参数模型](https://fastapi.tiangolo.com/tutorial/query-param-models/) · [响应模型与字段过滤](https://fastapi.tiangolo.com/tutorial/response-model/) · [同步与异步路径函数](https://fastapi.tiangolo.com/async/) · [两端联调](./integration)
