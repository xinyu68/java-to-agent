# Agent 常见架构模式

同样查 T30，发放服务已经超时，一个实现直接结束，另一个实现又查了普通订单条款。这多出来的一步是谁决定的？读一段 Agent 代码时，先找出选择下一步的地方。

## 把四个名字放到同一张图里

| 模式 | 关键问题 | 本例中的行为 |
|---|---|---|
| ReAct | 看到新结果后，下一步做什么 | 查发放，发现超时后停止判断 |
| Plan-and-Execute | 当前计划有哪些步骤，何时需要改计划 | 先列查发放、查条款，再依次执行 |
| Router | 这次请求应该发给谁 | 把扣费问题分给交易调查，把预售问题分给规则调查 |
| Supervisor | 谁负责协调任务直至结束 | 收到多个结果，发现证据缺口后再次委派 |

前两种主要讨论**决策的时机**，后两种主要讨论**把任务交给谁**。它们可以组合。协调者可以先制定计划，委派给一个按 ReAct 方式工作的调查员。路由器可以用普通条件分支，也可以用分类模型。

## 控制其他条件，只换执行策略

这里简化为两张已付款的普通订单 A17、T30，都已核实访问权限。发放记录为空用 `empty` 表示，服务超时用 `timeout` 表示。规则查询都能得到 A1。

下方用纯 Python 的 `next_tool` 代替模型选择，用固定元组代替规划器。这是解释控制流的对照实验。实际 ReAct 可以由模型根据观察提出新动作，实际规划器也可以按目标动态生成带条件的步骤。

<<< @/../examples/multi_labs/u02_patterns.py [multi_labs/u02_patterns.py]

```text
A17 react {'delivery': 'empty', 'rule': 'A1'}
A17 plan {'delivery': 'empty', 'rule': 'A1'}
T30 react {'delivery': 'timeout'}
T30 plan {'delivery': 'timeout', 'rule': 'A1'}
```

### 每轮选一个动作

`while (tool := next_tool(facts)) is not None` 会先调用函数，把返回值绑定到 `tool`，再判断是否结束。第一轮还没有发放结果，选择 `delivery`。第二轮读到 A17 查空，选择 `rule`。第三轮证据齐全，返回 `None`，循环退出。

改为 T30 后，第二轮观察到 `timeout`，既没有得出“发放为空”，也没有核实是否发放。循环在这里停止。实际模型有可能重复选择同一个工具，需要另外设置[执行上限](../agent/limits)。

### 先列步骤再执行

`plan` 分支先确定两项动作。这个计划没有条件，所以 T30 也读取了 A1。注意最后一行同时有 `'delivery': 'timeout'` 和 `'rule': 'A1'`。多拿到一条规则并没有消除查询超时。后面的业务判断仍须保留未知。

计划里如果写明“发放查空才查规则”，也可以跳过这一步。真正需要比较的是谁定义了条件、拿到新信息后谁有权修改它。

## 再看任务交给谁

```text [两种调度轨迹]
Router     收到请求 → 选择交易调查 → 返回结果
Supervisor 收到请求 → 委派交易调查 → 收到查空
           → 委派规则调查 → 收到预售例外 → 完成汇总
```

Router 通常完成一次分类与分发。Supervisor 会持有任务进度，读取调查结果，再决定继续委派还是结束。交易调查员只需要拿到当前订单及任务，并不需要获得整段客服对话。后面会分别实现两种模式。

::: details 自测 · 计划由模型生成，执行时还可以用普通 for 循环吗？
可以。先校验计划中的动作、参数和前置条件，执行器按约束推进。需要调整时，把已完成步骤和新证据交给规划器，保留原计划与调整后的差异。
:::

::: details 面试追问 · 如何看出多调用了一次规则查询的原因？
把计划版本、每步执行前的已知事实、选中的工具、返回状态连起来看。若计划生成时就无条件加入了规则查询，先检查规划逻辑。若计划已经写了条件，检查执行器有没有落实。
:::

## 自己动手

在 PyCharm 中运行 `multi_labs/u02_patterns.py`。先在 `act` 里打断点，观察 T30 两次策略各进入几次。再让计划支持跳过不需要的规则查询。

::: details 展开参考解法与验收结果
把计划分支的循环改成下面这段代码。先检查已有证据，再执行动作。

```python
for tool in plan:
    if tool == "rule" and facts.get("delivery") != "empty":
        continue
    facts[tool] = act(tool, order)
```

改动前 T30 两种策略分别进入 `act` 一次和两次。改动后都只进入一次，最终只保留 `{'delivery': 'timeout'}`。A17 仍保留两项证据。
:::

**Agent 架构进阶** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [LangChain Agent 循环](https://docs.langchain.com/oss/python/langchain/agents) · [Router 路由](https://docs.langchain.com/oss/python/langchain/multi-agent/router) · [Supervisor 与子智能体](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents)
