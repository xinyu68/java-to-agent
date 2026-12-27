<script setup>
import AgentLab from '../.vitepress/theme/AgentLab.vue'
</script>

# 条件路由与循环执行

一次支付查询结束后，未付款可以收尾，已扣款还要查发放。静态边只能表达“完成后固定去哪里”。让路由函数读取已更新的状态，才能选择不同出口。

## 把决策和动作拆成两个节点

- `plan` 读取现有事实，返回候选名或 finish。它本身不调用业务系统。
- `read` 执行一次允许的读取，把观察加入 facts。
- 条件边把业务动作名翻译成节点名，payment 和 delivery 都交给 read。
- read 总是回到 plan。每次成功观察后，未查项至少减少一个。

本例用确定性函数表达规划，换成真实模型时仍要限制允许的动作。`stream_mode="updates"` 逐步返回各节点的更新，便于查出是哪一步丢掉了字段。

## 跟一遍循环

<<< @/../examples/agent_labs/a12_routing.py [agent_labs/a12_routing.py]

```text
{'plan': {'route': 'payment'}}
{'read': {'facts': {'payment': 'paid'}}}
{'plan': {'route': 'delivery'}}
{'read': {'facts': {'payment': 'paid', 'delivery': 'empty'}}}
{'plan': {'route': 'finish'}}
```

第 3 行的更新只有 route，因为它只展示该节点刚刚返回的字段。第 4 行仍有 payment。read 使用字典展开，把旧事实和新观察组合成一个新的 facts。

## 循环靠什么停止

正常出口由 `finish` 显式指向 END。`recursion_limit` 是图执行步数的保护上限，不能直接拿它当模型计费次数。一个规划动作往往还要经过一个工具节点。达到图上限属于异常，应检查进度条件，不能只持续调大数字。

实验采用综合项目的完整路线，额外包含订单和检索。先选 T30，再换 A17 与 P40，留意分支依赖哪个观察。

<AgentLab mode="graph" />

::: details 给 plan 再添加一条固定指向 read 的边会怎样？
普通边和条件边都可能安排执行。即使路由决定结束，固定边仍可能调度 read。相互排斥的出口统一在一个路由中表达。
:::

::: details 如何证明一条循环有进展？
对这个脚本可验证每轮减少一个待查项。开放模型还要限制重复的工具参数、总轮数和耗时，保留退出原因。
:::

## 限制循环时，先解释每条退出路径

当支付结果为 `unpaid` 时，图仍然会从 `read` 回到 `plan`。已有付款事实足以结束调查，所以这次只出现三条更新。

```text [未付款的路径]
{'plan': {'route': 'payment'}}
{'read': {'facts': {'payment': 'unpaid'}}}
{'plan': {'route': 'finish'}}
```

三个状态更新只包含一次读取。若故意让 read 返回空字典，下一次 plan 会继续提议 payment。此时提高 `recursion_limit` 只能推迟报错。需要把“读完但没得到结果”表示为明确观察，并把连续重试次数或截止时间纳入条件。

下面是使用本页已编译对象 `app` 的异常处理片段。对原来需要五步的已付款路径，图步数上限 2 只够走完 `plan → read`，没有到达终点，所以进入异常分支。

```python
from langgraph.errors import GraphRecursionError

try:
    app.invoke({"facts": {}}, {"recursion_limit": 2})
except GraphRecursionError:
    print("图未完成，检查最后一次状态更新")
```

这时输出“图未完成，检查最后一次状态更新”。这里的上限计算图的执行步数，和第一节里的工具读取次数是两个指标。

::: details 图上限触发时，能把已经查到的付款事实当作最终回答吗？
可以在有可靠记录的前提下披露已经验证的部分，并标注缺失信息。不能推断发放成功或失败。正常收尾、业务拒绝、预算耗尽和图异常要分别统计，避免误把中止计入成功。
:::

## 明明查了两次，为什么还要查支付？

关键在 `{**state["facts"], name: value}`。前半段把已有事实展开，后半段放入新事实。如果只返回 `{name: value}`，第二次读完发放时付款记录会消失，`plan` 就又会要求查支付。这样两个键轮流覆盖，最后触发图步数上限。正确版本在第 4 次更新里同时有 `payment` 和 `delivery`，下一步才有足够信息结束。

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [工作流与 Agent](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [LangGraph 流式事件](https://docs.langchain.com/oss/python/langgraph/streaming)
