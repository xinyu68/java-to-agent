# Agent 的核心组成

“帮我退款”和“查一下退款进度”只有几个字的差别。模型可能读错意图。如果系统把它输出的函数名直接交给解释器，语言偏差就变成了真实操作。我们先把**建议动作**和**执行权限**分开。

## 拆开一次动作

| 组件 | 本例中有什么 | 谁维护 |
|---|---|---|
| 目标 | 核实 A17 的支付情况 | 用户请求经过校验 |
| 模型与规划策略 | 提议调用 payment | 模型或脚本 |
| 状态与记忆 | 已核实的订单号和事实 | 应用维护当前任务 |
| 工具 | 订单号映射到支付状态 | 业务服务 |
| 执行器 | 校验权限，调用工具，回写事实 | 服务端代码 |

短任务只需要选下一步。复杂任务可先生成计划，再按每次观察调整。计划是提议，不能充当执行凭证。

## 保证模型改不了订单号

`Context` 是任务上下文。`allowed` 是当前身份能使用的工具集合。`facts` 通过 `default_factory` 为每个实例创建独立字典。这里仅让选择器返回动作名。

<<< @/../examples/agent_labs/a03_parts.py [agent_labs/a03_parts.py]

```text
ok {'payment': 'paid'}
denied {'payment': 'paid'}
ok {'payment': 'unknown'}
```

### ok 能证明 B01 已扣款吗

把例子拆成一次调用的三个返回点。`allowed` 里有没有 `payment` 是权限检查。`step` 的 `ok` 表示处理器执行完、观察结果已写回。最后还得读取 `ctx.facts["payment"]`，才能知道这次查到了什么。这里的最小字典只有 A17，查 B01 会返回 `unknown`。完整应用里的 B01 另属 Bob，不能把这个小字典当成真实授权系统。

| 调用 | 处理器实际执行 | 新的付款证据 | 可以对用户说什么 |
|---|---|---|---|
| A17 请求 payment | 是 | paid | 本次查询确认已支付 |
| A17 请求 refund | 否 | 没有新证据 | 操作未执行，既有付款事实不变 |
| B01 请求 payment | 是 | unknown | 目前无法确认，不能复用 A17 的结果 |

在 PyCharm 把断点放在 `ctx.facts[proposal] = ...`。第一、三次调用应停住，中间那次应提前返回。然后把最后一个判断改成 `if step(other, "payment") == "ok": print("已扣款")`，会得到一句错误结论。用下面的练习把它拦下。

::: details 独立练习 · 只允许已确认 paid 的观察产生肯定答复
```python
def summarize(ctx, action):
    if step(ctx, action) != "ok":
        return "操作未执行"
    if action == "payment" and ctx.facts.get("payment") == "paid":
        return "已扣款"
    return "待核实"

assert summarize(case, "payment") == "已扣款"
assert summarize(other, "payment") == "待核实"
assert summarize(case, "refund") == "操作未执行"
```

追加到同一个脚本末尾再右键运行。即使 A17 已有 `paid`，拒绝退款动作时仍应优先说明动作没执行。把两次查询顺序交换，结果应只随各自输入变化。
:::

第一步读取成功，第二步尝试退款。返回 `denied` 后仍可看到第一次的事实，因为拒绝发生在写入之前。若把所有提议都当成已执行的记录，后面的回答就可能出现“已退款”。

## 两道检查各管什么

注册表回答“程序实现了什么”。授权集合回答“这次任务可以用什么”。两道检查缺一不可。实际系统还要在业务服务里验证资源归属，不能依赖模型看不到敏感工具。

可以把执行器类比成 Java 的命令分发器。`Map<String, Handler>` 负责找到处理器。认证、授权、校验、审计和超时依旧由程序实现。

::: details 自测 · 另建一个 Context 会看到上一笔订单的 facts 吗？
每次构造都由工厂生成新字典。若人为把同一个字典传给多个对象，它们仍会共享引用。
:::

::: details 面试追问 · 为什么不给模型完整的业务对象？
它只需要与当前决策有关的字段。服务端保留订单和身份绑定，缩小暴露范围，也减少跨轮传输和过期数据。
:::

## 哪些值可以写进任务状态

现在收到两条消息，用户说“昨晚已付款”，支付服务刚返回 `unpaid`。混进同一个 `status` 字段后，谁最后写入谁就可能决定结果。可以先按来源拆开。

```python [独立运行 · 区分主张和事实]
request = {"order": "A17", "claim": "昨晚已付款"}
facts = {"payment": {"value": "unpaid", "source": "payment_api", "revision": 3}}
proposal = {"name": "delivery"}
allowed = {"delivery"} if facts["payment"]["value"] == "paid" else set()
print(proposal["name"] in allowed, request["claim"], facts["payment"]["value"])
```

输出 `False 昨晚已付款 unpaid`。这是单独构造的冲突样本。用户描述要保留，便于进一步核对支付渠道或交易号。不能把付款记录改成 paid，也不能宣布用户一定没付过钱。

沿用 Java 工程里的职责边界，入参对象表达用户诉求，服务层上下文绑定可信身份，查询结果记录时间与来源，执行日志保留允许或拒绝的原因。后续模型可以建议下一步，但只有通过业务校验的工具结果能更新事实。

## 自己动手

在 PyCharm 中运行 `agent_labs/a03_parts.py`。构造 `Context("A17", set())`。再把 `refund` 加进允许集合，但不要注册实现。

::: details 展开参考解法与验收结果
两次调用都应返回 `denied`，事实为空。第一种缺授权，第二种缺处理器。可在内部日志分别标注原因，对外统一返回不可用。
:::

**Agent 核心原理** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [LangChain Agents](https://docs.langchain.com/oss/python/langchain/agents) · [工具定义](https://docs.langchain.com/oss/python/langchain/tools)
