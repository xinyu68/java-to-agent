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

## 限制循环时，先解释每条退出路径

将上面的 payment 读操作临时改成返回 unpaid，仍然保留回到 plan 的边。打断点观察更新序列。

```text [未付款的路径]
{'plan': {'route': 'payment'}}
{'read': {'facts': {'payment': 'unpaid'}}}
{'plan': {'route': 'finish'}}
```

三个状态更新只包含一次读取。若故意让 read 返回空字典，下一次 plan 会继续提议 payment。此时提高 `recursion_limit` 只能推迟报错。需要把“读完但没得到结果”表示为明确观察，并把连续重试次数或截止时间纳入条件。

在 PyCharm 把下面的代码追加到原实验末尾。它刻意给正常的五步链路一个过低的图步数上限，验证异常出口。运行后恢复原来的 paid 和 read 实现。

```python
from langgraph.errors import GraphRecursionError

try:
    app.invoke({"facts": {}}, {"recursion_limit": 2})
except GraphRecursionError:
    print("图未完成，检查最后一次状态更新")
```

::: details 面试追问 · 图上限触发时，能把已经查到的付款事实当作最终回答吗？
可以在有可靠记录的前提下披露已经验证的部分，并标注缺失信息。不能推断发放成功或失败。正常收尾、业务拒绝、预算耗尽和图异常要分别统计，避免误把中止计入成功。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a12_routing.py`。将 read 中支付结果改为 `unpaid`，再把 facts 更新改成只返回最新键并恢复 paid，观察区别。

::: details 展开参考解法与验收结果
未支付时只需 plan、read、plan 三步。只保留新键时 payment 与 delivery 互相覆盖，会触发 `GraphRecursionError`。修复时保留原字典内容。
:::

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [工作流与 Agent](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [LangGraph 流式事件](https://docs.langchain.com/oss/python/langgraph/streaming)
