# 工具注册与统一执行器

让模型输出 `{"order":"A17"}` 没有解决两个问题。这个值是否符合格式？当前用户是否有权查看 A17？第一问适合 Pydantic，第二问需要业务上下文。

## 定义工具契约

一个工具通常要有名字、用途描述、输入结构和稳定的返回类型。描述帮助模型选择，Schema 约束形状。`Arguments.model_json_schema()` 可以把下面的输入模型导成 JSON Schema。暴露给供应商前要核对它支持的约束。

在 Java 里，DTO 上的格式校验能拦截非法编号，却不能证明这张订单归当前用户。这里的 `extra="forbid"` 还会拒绝模型顺手传入身份字段。

## 只允许通过注册表调用

`registry` 相当于允许执行的处理器映射。`visible` 来自已认证的服务端上下文。本例让同一个工具接收三份不同参数。

<<< @/../examples/agent_labs/a06_tools.py [agent_labs/a06_tools.py]

```text
paid
invalid
unavailable
```

第二次请求多传了 `owner`，还没进入业务查询就被拒绝。第三次编号合法，但不在可见集合里。实际查询应同时带上服务端租户与资源条件，避免先查出别人数据再做内存过滤。

## 让失败可以被处理

| 内部原因 | 对决策层返回 | 建议动作 |
|---|---|---|
| 参数不合法 | invalid 和必要的字段提示 | 给一次重新生成的机会 |
| 不可见或工具未开放 | unavailable | 停止，不枚举其他编号 |
| 下游网络超时 | unknown 和请求编号 | 只读操作按预算重试 |
| 下游成功，确实无数据 | empty | 按业务规则判断 |

不要用动态求值执行工具名。返回异常时也不要把堆栈、连接配置或完整请求交给模型。

::: details 自测 · 正则校验通过就能直接查数据库吗？
不能。还要确认身份、资源范围、允许的操作，并使用参数化查询。
:::

::: details 面试追问 · 工具注册在全局还是每次构造？
不变的工具描述可以共享。当前身份、可见资源和调用预算应在请求级绑定，避免全局可变状态造成串用。
:::

## 动态工具列表为什么应该每轮重算

注册表里有查询订单、查询支付、查询发放、查找条款四个只读处理器。A17 已绑定给 Alice，任务必须先核对订单。把“程序实现过的动作”“当前角色获准的动作”和“当前证据还需要的动作”求交集。

```python [独立运行 · 固定输出顺序]
registered = ["query_order", "query_payment", "query_delivery", "search_rules"]
grants = {"query_order", "query_payment", "query_delivery"}
for needed in [{"query_order"}, {"query_payment", "query_delivery"}, {"search_rules"}]:
    print([name for name in registered if name in grants and name in needed])
```

```text
['query_order']
['query_payment', 'query_delivery']
[]
```

最后一步仍缺条款，但当前角色没有权限。给上层返回“缺少必要权限”或转交授权人员。另一个也会得到空列表的情况是证据已经齐全，应该正常结束。**没有工具可选时，先判断是否已经满足目标。**

模型可能沿用上轮的旧选择。即使当前请求只公布查询订单，也要在分派时重新检查业务条件。到[中间件实验](./middleware)看一次真实拦截，并用调用计数验证非法请求没有到达处理器。

## 自己动手

在 PyCharm 中运行 `agent_labs/a06_tools.py`。给输入增加一个整数参数 `limit`，默认 5，范围 1 到 20。传入字符串 `"5"` 和数字 21。

::: details 展开参考解法与验收结果
在模型添加 `limit: int = Field(default=5, ge=1, le=20)`。严格模式下字符串和越界整数均返回 invalid，省略时原样例仍能通过。
:::

**从零实现一个 Agent** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [工具定义](https://docs.langchain.com/oss/python/langchain/tools) · [Pydantic 模型](https://docs.pydantic.dev/latest/concepts/models/)
