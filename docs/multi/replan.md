<script setup>
import MultiLab from '../.vitepress/theme/MultiLab.vue'
</script>

# 动态任务拆解与重新规划

三笔订单都已确认属于 Alice，且在 10:00 支付成功。现在是 10:20，原计划是查发放、查规则、写报告。第一步若返回超时，背完所有规则也无法证明用户没有收到商品。接下来应该更换任务。

## 先操作一次计划

轮流选 A17、T30、P40，逐步观察调查路径。把手指停在第一次发放查询完成的地方，先猜下一步需要哪一种证据。

<MultiLab mode="plan" />

| 首次观察 | 尚缺的证据 | 重新安排的任务 |
|---|---|---|
| A17 普通商品，查空 | 普通订单适用的宽限期 | 查到 A1，超过 15 分钟，进入人工复核 |
| T30 查询超时 | 是否存在发放记录 | 按课堂策略补查一次，仍然超时就保留未知 |
| P40 预售商品，查空 | 预售的特殊规定 | 查到 A2，提示核对约定发货日 |

**重试**是再次尝试某个动作。**重新规划**要根据当前事实决定还有什么值得做。它可以安排一次补查，也可以删掉原计划中的规则检索，甚至直接结束。两次查询都超时，不能靠增加反思次数把结论改成未到账。

## 保留已验证的结果，只改未完成部分

下面用一个函数实现短计划，每次只选一个动作或终态。`facts` 保留最新事实，`trace` 记录每次读取，`attempts` 只计发放查询次数。模拟补查始终返回同一状态，无真实等待和网络请求。

<<< @/../examples/multi_labs/u11_replan.py [multi_labs/u11_replan.py]

```text
A17 [('delivery', 'empty'), ('rule', 'A1')] review
P40 [('delivery', 'empty'), ('rule', 'A2')] presale
T30 [('delivery', 'timeout'), ('delivery', 'timeout')] unknown
A17 [('delivery', 'empty')] budget_exhausted
```

沿着 T30 推演一次。

1. 没有发放结果，规划器选 delivery。第一次查询返回 timeout，尝试数为 1。
2. 规划器发现发放状态未知，并且补查额度尚在，再选一次 delivery。已经核实的支付记录不用重查。
3. 第二次仍然超时。`attempts` 已达到 2，返回 unknown。`facts` 中只有最新值，`trace` 可以证明发生了两次读取。

最后一行使用不同的总预算。A17 有一条成功查空的证据，却没有额度读取适用规则，因此停在 budget_exhausted。这个结果描述的是执行过程，不能拿来代替业务结论。

## 执行预算与业务事实分开

本例把终态判断放在预算检查之前。一次读取恰好花光预算，但证据已经齐全，仍然可以在本地计算结论。只有下一步还要消耗读取次数时才拒绝。若接入模型，每轮规划也会耗时和消耗 Token，需要独立设置规划轮数和整个请求的截止时间。

和 Java RPC 重试一样，生产系统要明确由哪一层重试、是否需要退避、是否会重复写入。这里补查的是只读动作。真实等待可能跨过业务时间边界，复核时要重新检查证据的新鲜度。更多例子见[传输超时与业务超时](../mcp/reliability)。

::: details 自测 · 把 A17 的预算从 1 改成 2，最后会显示什么？
两次读取刚好拿到 empty 和 A1。下一轮直接返回 review，不再发出第三次读取。等待人工复核和已经创建工单是两个不同状态。
:::

::: details 面试追问 · 如何防止模型在两个计划之间反复切换？
由执行器维护已完成动作、同一动作次数、总预算和最近的新证据。连续几轮无进展就停止，保存证据与停止原因。模型重写计划时不得重置这些计数。
:::

## 自己动手

在 PyCharm 打开 `multi_labs/u11_replan.py`。模拟 T30 第一次查询超时，第二次查到已发放。检查是否还会读取条款。

::: details 展开参考解法与验收结果
把 `facts[action] = status` 修改为以下一行，位置仍在发放查询分支内。

```py
facts[action] = "sent" if order == "T30" and attempts == 2 else status
```

应看到 `T30 [('delivery', 'timeout'), ('delivery', 'sent')] delivered`，轨迹里没有 rule，A17 和 P40 保持原样。
:::

**任务规划与自主执行** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [LangGraph 中的错误处理](https://docs.langchain.com/oss/python/langgraph/thinking-in-graph-api) · [LangChain 重新规划示例](https://www.langchain.com/blog/planning-agents)
