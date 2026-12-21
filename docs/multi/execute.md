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

代码中的 `planner` 是一个可切换顺序的离线替身。`Plan.model_validate` 使用 Pydantic v2。`ROWS` 只含 Alice 有权查看的两条课堂记录，三个读取函数用元组字段模拟各服务的结果，全程无需模型密钥。

<<< @/../examples/multi_labs/u10_execute.py [multi_labs/u10_execute.py]

```text
{'query_order': '普通', 'query_payment': 'paid', 'query_delivery': 'empty'}
{'query_order': '普通', 'query_delivery': 'timeout', 'query_payment': 'paid'}
{'query_order': 'not_found'}
extra_forbidden
顺序或覆盖范围有误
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

::: details 自测 · 为什么不读到一个合法动作就立刻执行？
假设前两个动作合法，最后一个却是重复扣款请求。逐条执行可能在发现整份计划不合格前就读了数据、占用了额度。先检查整个阶段，可以把格式和顺序错误挡在请求之前。
:::

::: details 面试追问 · 计划已经审核过，还要在业务接口鉴权吗？
要。审核至执行之间权限和资源状态都可能变化。每个数据服务都应核对真实调用身份与资源范围。计划只能描述意图。
:::

## 计划已经通过检查，为什么执行前还要再看一次

10:20 计划中允许按顺序读取订单、支付和发放。10:21 查询支付返回 unpaid。如果执行器把旧计划当成固定脚本，接着查发放会浪费一次请求，甚至使报告误用另一条流水。

```python [可独立运行 · 只在依赖满足时消费动作]
def following(plan, facts):
    if facts.get("payment") == "unpaid":
        return []
    return [name for name in plan if name not in facts]

steps = ["order", "payment", "delivery"]
print(following(steps, {"order": "A17", "payment": "unpaid"}))
print(following(steps, {"order": "A17", "payment": "paid"}))
```

依次输出 `[]` 和 `['delivery']`。这段程序假设计划已通过动作、依赖与身份校验。实际执行仍要重新检查当前权限和剩余预算。为每个动作记录执行、跳过或阻止的原因。否则看见只读取两次时，无法分辨是正常提前结束，还是第三个动作因错误丢失。

**接到 Java 服务。** 使用明确的动作枚举映射到预先注册的只读方法。订单号来自已经核对的任务对象。模型传来的描述可以帮助解释选择原因，不可直接映射成任意接口名。

## 自己动手

在 PyCharm 中运行 `multi_labs/u10_execute.py`。给 `bad` 遍历的列表多加两项，一项把订单检查移到末尾，另一项把发放动作替换为 create_ticket。

::: details 展开参考解法与验收结果
在原列表的末尾追加以下两个元素。

```py
{"actions": ["query_delivery", "query_payment", "query_order"]},
{"actions": ["query_order", "query_payment", "create_ticket"]},
```

最后两行应依次显示 `顺序或覆盖范围有误` 和 `literal_error`。在 `ROWS.get(order)` 处放一个断点，确认这两项都没有走到查询。
:::

**任务规划与自主执行** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [LangChain 规划与执行模式](https://www.langchain.com/blog/planning-agents) · [结构化输出](https://docs.langchain.com/oss/python/langchain/structured-output) · [Pydantic 模型](https://pydantic.dev/docs/validation/latest/concepts/models/)
