# 工具注册与统一执行器

让模型输出 `{"order":"A17"}` 没有解决两个问题。这个值是否符合格式？当前用户是否有权查看 A17？第一问适合 Pydantic，第二问需要业务上下文。

## 定义工具契约

一个工具通常要有名字、用途描述、输入结构和稳定的返回类型。描述帮助模型选择，Schema 约束形状。`Arguments.model_json_schema()` 可以把下面的输入模型导成 JSON Schema。暴露给供应商前要核对它支持的约束。

在 Java 里，DTO 上的格式校验能拦截非法编号，却不能证明这张订单归当前用户。这里的 `extra="forbid"` 还会拒绝模型顺手传入身份字段。

## 只允许通过注册表调用

`registry` 是工具名到函数的映射。假设 Alice 同时拥有 A17 和 D20，页面上点的是“查 A17”。即使她有权查看 D20，也不能拿 D20 的扣款记录来回答 A17。`visible` 和本次绑定的 `order` 要分别校验。

<<< @/../examples/agent_labs/a06_tools.py#dispatch [a06_tools.py · 参数和分派]

先把这一段单独放到 PyCharm 的 `a06_tools.py`，解释器要有 Pydantic 2。用下列探针代替真实订单库。`calls` 只在处理器内部追加，能区分“拦在门口”和“查完再丢弃”。

```python [接上段 · 四次请求只应读一次]
calls = []


def read_payment(order):
    calls.append(order)
    return "paid"


grants = {"payment"}
context = dict(order="A17", visible={"A17", "D20"}, grants=grants,
               needed={"payment"}, registry={"payment": read_payment})
for data in ({"order": "A17"}, {"order": "A17", "owner": "alice"}, {"order": "D20"}):
    print(dispatch("payment", data, **context))
grants.clear()
print(dispatch("payment", {"order": "A17"}, **context))
print(calls)
```

```text
paid
invalid
unavailable
unavailable
['A17']
```

第二次即使猜对身份也多传了 `owner`。第三次编号合法且可见，却与当前任务不符。第四次参数完全正确，但授权已撤回。最后三次合计新增读取为零。真实查询还要把服务端租户和资源约束带进数据库，避免先查出别人数据再做内存过滤。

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

## 接回上一章，模拟模型选完后权限改变

保留第一段的 `dispatch`。把[上一章](./loop)的 `a05_loop.py` 放在同一目录，接着写下两段。也可以直接打开配套的 `agent_labs/a06_tools.py`。这里的 `needed` 从支付开始，只有确实扣款才需要查发放。`available` 在选择前算候选，`invoke` 在执行前读取当前授权。同一份 `grants` 对象的内容可以改变。

<<< @/../examples/agent_labs/a06_tools.py#integrate [a06_tools.py · 为 run 提供两个函数]

<<< @/../examples/agent_labs/a06_tools.py#demo [a06_tools.py · 本地选择器和入口]

在 `needed.remove(name)` 和 `return registry[name](order)` 下断点。正常运行配套文件的前三行是 `paid / invalid / unavailable`。末行是 `状态未知 ['paid', 'timeout']`。第一次 `needed` 从 payment 切换到 delivery，第二次变为空，第三轮交给选择器结束。示例编号按消息长度生成，所以第二次是 c3，配对只要求唯一且一致。

```python [追加到文件末尾 · 选择时还有权限，执行时已经撤销]
seen = []
grants = {"payment"}


def revoked(messages, offered):
    assert offered == ("payment",)
    grants.clear()
    return choose(messages, offered)


try:
    investigate("A17", revoked, {"payment": lambda code: seen.append(code) or "paid"},
                {"A17", "D20"}, grants)
except PermissionError as error:
    print(error, seen)
```

应打印 `工具或订单不可用 []`。若只在构造候选时检查一次，`seen` 会多出 A17。这里用可变集合模拟授权变更。真实服务需要在执行边界读取有效授权，并在实际数据访问层约束范围。这个执行器只管**能否查**。若模型提前结束并声称扣款，仍须像[LangChain 实验](./langchain)那样核对**能否回答**。

## 自己动手

在 PyCharm 中运行 `agent_labs/a06_tools.py`。给输入增加一个整数参数 `limit`，默认 5，范围 1 到 20。传入字符串 `"5"` 和数字 21。

::: details 展开参考解法与验收结果
在模型添加 `limit: int = Field(default=5, ge=1, le=20)`。严格模式下字符串和越界整数均返回 invalid，省略时原样例仍能通过。
:::

**从零实现一个 Agent** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [工具定义](https://docs.langchain.com/oss/python/langchain/tools) · [Pydantic 模型](https://docs.pydantic.dev/latest/concepts/models/)
