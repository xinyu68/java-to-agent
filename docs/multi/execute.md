# Plan-and-Execute 开发实战

给助手一句“核查 A17 是否扣款，发放记录是什么”，要求它先交一份可审核的计划，检查通过再读取业务数据。这里的目标只覆盖交易事实，何时该转人工留给后续判断。

## 规划器和执行器各管什么

Planner 提议做哪些动作、按什么顺序做。Executor 核实计划符合当前目标，将动作映射到自己已经注册的实现，并保存实际结果。在 Java 项目里可以先把计划想成一个带枚举字段的请求 DTO，真正执行的是应用服务。

这次允许三种动作。先检查订单，随后支付和发放可以交换。身份从会话确定，订单号由调用方单独绑定。下方是允许提交的其中一份计划。

```json
{
  "actions": ["query_order", "query_delivery", "query_payment"]
}
```

计划没有结果字段。即使规划器很确定用户已经扣款，也必须等查询返回才能写入证据。

## 先校验整份计划，再执行第一步

代码中的 `planner` 是一个可切换顺序的离线替身。`Plan.model_validate` 使用 Pydantic v2。`ROWS` 只含 Alice 有权查看的三条课堂记录，三个读取函数用元组字段模拟各服务的结果，全程无需模型密钥。

<<< @/../examples/multi_labs/u10_execute.py [multi_labs/u10_execute.py]

```text
{'query_order': '普通', 'query_payment': 'paid', 'query_delivery': 'empty'}
{'query_order': '普通', 'query_delivery': 'timeout', 'query_payment': 'paid'}
{'query_order': 'not_found'}
extra_forbidden
顺序或覆盖范围有误
读取 query_order → 读取 query_payment → 跳过 query_delivery unpaid
读取 query_order → 读取 query_delivery → 读取 query_payment unpaid
```

按调用顺序看第一组结果。执行器确认动作名称和数量，再检查是否各出现一次、订单查询是否排在第一位。随后从授权视图里取订单，最后按动作顺序调用对应的读取函数。字典按插入顺序显示，所以第二行能看出发放先于付款。这次工具返回 `timeout`，仅表示发放状态未知，支付仍然有自己的证据。

| 输入变化 | 在哪里停止 | 为什么 |
|---|---|---|
| 订单换成 B01 | 授权视图 | 返回 not_found，不暴露归属或余额 |
| 增加 owner 字段 | 数据校验 | extra="forbid" 拒绝额外字段 |
| 付款动作写两次 | 业务校验 | 每个名称都合法，但少查了发放 |
| 换成 create_ticket | 动作枚举 | 写入能力不在只读动作范围内 |

注意 `ValidationError` 也是 `ValueError` 的子类，捕获顺序写反会让两类失败都走通用分支。

## 换成语言模型后保留哪些检查

可把 `Plan.model_json_schema()` 作为[结构化输出](../llm/schema)约束，说明工作目标和允许的顺序。拿到结果后仍然要走本地执行器。模型输出的 JSON 即使格式正确，也可能漏查、重复查询或者试图变更订单范围。实际使用[第七篇的工具服务](../mcp/calling)时，先完成服务发现和授权，再把核准的动作名绑定到调用函数。

本例的三步已经很固定，直接由程序生成计划通常更简单。引入 Planner 的价值要在存在多种可选取证路径时验证。若每一步都需要上一轮的新结果，可以一次规划一个小阶段。

::: details 为什么不读到一个合法动作就立刻执行？
假设前两个动作合法，最后一个却是重复扣款请求。逐条执行可能在发现整份计划不合格前就读了数据、占用了额度。先检查整个阶段，可以把格式和顺序错误挡在请求之前。
:::

::: details 计划已经审核过，还要在业务接口鉴权吗？
要。审核至执行之间权限和资源状态都可能变化。每个数据服务都应核对真实调用身份与资源范围。计划只能描述意图。
:::

## 同一笔 U50，为什么两种顺序的读取次数不同

最后两行都是 U50。两份计划都含三个动作，也都通过了整体验证。区别出现在循环的第三次迭代。

| 当前步骤 | 支付优先 | 发放优先 |
|---|---|---|
| 1 | 确认 U50 可见 | 确认 U50 可见 |
| 2 | 收到 `query_payment=unpaid` | 收到 `query_delivery=empty`，还不知道付款状态 |
| 3 | 检查付款事实，跳过发放读取 | 收到 `query_payment=unpaid` |
| 已发出的读取 | 2 次 | 3 次，保留已完成的发放记录 |

上面的完整程序定义了 `planner` 和 `execute`。这里直接调用它们，两次传入相同的 U50。每次都从空的 `trace` 开始，避免把上一次的读取也统计进来。

```python
from multi_labs.u10_execute import execute, planner

for preferred in (False, True):
    trace = []
    facts = execute("U50", planner(preferred), trace=trace)
    print(trace)
    print(facts)
```

```text
['读取 query_order', '读取 query_payment', '跳过 query_delivery']
{'query_order': '普通', 'query_payment': 'unpaid'}
['读取 query_order', '读取 query_delivery', '读取 query_payment']
{'query_order': '普通', 'query_delivery': 'empty', 'query_payment': 'unpaid'}
```

两条轨迹都写了三项。第一条最后写的是“跳过”，实际只读了两次，返回的字典中也没有 `query_delivery` 这个键。

`facts.get("query_payment")` 用的键必须与写入事实的动作名完全相同。若写成 `get("payment")`，即使已经收到未付款，取出的仍是 `None`，程序就会发出多余的请求。`continue` 让当前动作停在调用 `readers[name]()` 之前。

发放优先时，付款结果出现得晚，程序无法撤回已经发生的读取。报告仍以未付款为依据，不能把先前的 `empty` 解释成“扣款后的发放异常”。

## 两种非法计划，分别被谁拦住

`["query_delivery", "query_payment", "query_order"]` 的名字都合法，到了顺序检查才会失败。`["query_order", "query_payment", "create_ticket"]` 连动作类型检查都过不了，会得到 `literal_error`。这两条路径都不会访问 `ROWS`。

**任务规划与自主执行** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [LangChain 规划与执行模式](https://www.langchain.com/blog/planning-agents) · [结构化输出](https://docs.langchain.com/oss/python/langchain/structured-output) · [Pydantic 模型](https://pydantic.dev/docs/validation/latest/concepts/models/)
