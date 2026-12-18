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

::: details 自测 · 给 plan 再添加一条固定指向 read 的边会怎样？
普通边和条件边都可能安排执行。即使路由决定结束，固定边仍可能调度 read。相互排斥的出口统一在一个路由中表达。
:::

::: details 面试追问 · 如何证明一条循环有进展？
对这个脚本可验证每轮减少一个待查项。开放模型还要限制重复的工具参数、总轮数和耗时，保留退出原因。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a12_routing.py`。将 read 中支付结果改为 `unpaid`，再把 facts 更新改成只返回最新键并恢复 paid，观察区别。

::: details 展开参考解法与验收结果
未支付时只需 plan、read、plan 三步。只保留新键时 payment 与 delivery 互相覆盖，会触发 `GraphRecursionError`。修复时保留原字典内容。
:::

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [工作流与 Agent](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [LangGraph 流式事件](https://docs.langchain.com/oss/python/langgraph/streaming)
