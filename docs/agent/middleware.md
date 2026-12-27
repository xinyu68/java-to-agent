# LangChain Middleware 与 Runtime

Alice 打开订单 A17，只获得“核对支付”的权限。界面上已经隐藏“查询发放”，模型却从上一轮历史里再一次提出 `query_delivery`。这条请求能到达发放服务吗？换成同样能查支付的 Bob，他能读 A17 吗？

这一章把两个问题分开做。在模型请求发出前缩小工具列表，在执行时再次校验，最后由业务查询确认资源归属。**三步分别解决选项过多、违规调用和跨用户读取。**

## 先认识四个数据位置

| 位置 | 本题的例子 | 生命周期 |
|---|---|---|
| `request.tools` | 支付和发放工具，按轮次筛选 | 本次模型调用 |
| `runtime.context` | 可信用户、订单和被授予的操作 | 调用方为本次运行提供 |
| `state["messages"]` | 问题、模型提出的工具请求、工具结果 | 一次任务，接入检查点后可跨轮保存 |
| `runtime.store` | 经允许跨会话使用的偏好 | 由应用配置存储与读写策略 |

把运行上下文类比为 Java 业务服务中显式传递的请求上下文。调用方从可信身份与业务请求构建它，交给框架注入。恢复检查点时重新建立身份与权限，尤其要考虑等待审批期间已经撤权的情况。持久化的历史消息没有授权效力。

## 让身份留在工具内部

下面的 `Scope` 固定了这次调用的三个输入。`frozen=True` 阻止对字段重新赋值，授权集合也使用不可变的 `frozenset`。这让多个步骤共享的意图更清楚。谁有资格创建这个对象，仍由服务端入口决定。

<<< @/../examples/try_middleware.py#context [try_middleware.py · 权限与工具]

`execute(owner, order, name)` 是本篇已有的合成订单查询。A17 属于 Alice，其支付状态为 paid。Bob 查同一笔时抛出 `PermissionError`。两个工具都从 `ToolRuntime` 拿到调用上下文。模型只选工具，调用参数应为 `{}`。

模型能填写的字段由工具模式决定。下面只读取其中的 `properties`。

```python [查看模型可见的输入]
from try_middleware import query_payment

print(query_payment.tool_call_schema.model_json_schema()["properties"])
```

```text
{}
```

空字典表示没有可填写的业务字段。`runtime` 由框架注入。将普通参数命名为 runtime 可能碰到保留参数的特殊处理。若要让模型提供一个枚举值，就另设业务字段并限制可选值。

## 两个拦截点怎样配合

<<< @/../examples/try_middleware.py#hooks [try_middleware.py · 模型请求和工具请求]

先看 `advertise`。模型调用前，筛出授权集合内的工具，借助 `request.override` 生成修改后的请求。每个请求各有自己的候选，避免修改整个应用共享的工具列表。

再看 `enforce`。即使模型提出了不在本轮列表中的工具，也会检查授权与空参数约束。两者都通过才进入 `handler(request)`。查询层拒绝访问时，中间件只给模型一个关联到原始 `tool_call_id` 的错误结果。上游如果要处理网络超时，可增加单独的明确分支，避免将代码错误一概解释成“无权访问”。

| 需求 | 优先考虑的钩子 | 容易漏掉的行为 |
|---|---|---|
| 每轮调用前查看当前状态 | `before_model` | 多次调用模型时会触发多次 |
| 按本轮身份改变工具列表 | `wrap_model_call` | 替换请求后，把新请求交给 handler |
| 校验、短路或包装一次工具执行 | `wrap_tool_call` | 被拒绝时也要返回带关联编号的结果 |
| 在单次运行结束时观察状态 | `after_agent` | 进程崩溃时不能依赖它完成关键清理 |

同一层包裹多个处理器时，先画进入和返回路径。例如外侧计时、内侧重试，外侧观察到整个重试用时。把顺序调换，计时可能分散为多段。工具若有副作用，重复调用 handler 之前必须考虑幂等。

## 把一条故意选错的请求送进去

上面的函数和装饰器来自 `langchain.agents.middleware`，工具来自 `langchain.tools`。用如下代码把它们装到 `create_agent` 中。

<<< @/../examples/try_middleware.py#run [try_middleware.py · 装配与调用]

`Script` 是本地聊天模型替身。它在 `bind_tools` 时记录实际收到的工具名，生成时仍按预设消息发出请求。这样才能稳定制造“实际看不到某个工具，却仍然试图调用”的反例。模型回放的第二条固定文本只是为了结束对话，验收应读取中间那条 `ToolMessage`。

实验使用 Python 3.12、LangChain 1.7.0 与 LangGraph 1.3.4。对应[配套工程](../reference#agent)中的 `try_middleware.py`。本章使用同步钩子与 `invoke`，无需配置密钥。异步服务要一并验证所用中间件的异步实现与 `ainvoke` 路径。

```text [实测 · 用户、已展示的工具、提出的工具、关联编号、结果状态、内容]
alice ['query_payment'] query_payment c1 success paid
alice ['query_payment'] query_delivery c1 error 不可用
bob ['query_payment'] query_payment c1 error 不可用
```

::: details 后两行都返回“不可用”，如何证明走的路径不同？
`tests/test_agent_decision.py` 中的 `test_authorization` 在真正查询前记录进入次数。第二行没有调用业务查询。第三行进入了一次，业务层核对归属后拒绝。只看界面上的字样，无法证明两道检查都有效。
:::

## 候选里能看到工具，就一定能执行吗？

这两次调用都允许查支付和发放，只改变提议的内容。`visible[0]` 是模型第一次看到的列表，`reply` 是工具层发回的消息。

```python
from try_middleware import Scope, run

scope = Scope("alice", "A17", frozenset({"query_payment", "query_delivery"}))
for name, args in [("query_delivery", {}), ("query_payment", {"owner": "bob"})]:
    visible, reply = run(scope, name, args)
    print(visible[0], reply.status, reply.content)
```

```text
['query_payment', 'query_delivery'] success empty
['query_payment', 'query_delivery'] error 不可用
```

第一行确实查了一次发放，查空是一个有效结果。第二行多传了 `owner`，空参数检查在执行前就拒绝了它。这次没有查询支付记录。其他工具若需要业务参数，也要按各自的契约检查允许的字段和取值。

::: details 怎样证明 A17 的支付结果没有出现在 Bob 的模型输入里？
对每轮传给模型的消息进行受控测试。在 Bob 的第二轮，检查工具消息只有关联编号与“不可用”，没有 paid 或原始订单。还要检查与身份关联的会话、检查点和缓存，避免复用 Alice 的历史。真实环境使用合成材料做验收，不在日志中长期保存完整对话。
:::

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Runtime](https://docs.langchain.com/oss/python/langchain/runtime) · [自定义中间件](https://docs.langchain.com/oss/python/langchain/middleware/custom) · [工具与运行上下文](https://docs.langchain.com/oss/python/langchain/tools) · [上下文工程](https://docs.langchain.com/oss/python/langchain/context-engineering)
