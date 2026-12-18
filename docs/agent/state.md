<script setup>
import AgentLab from '../.vitepress/theme/AgentLab.vue'
</script>

# LangGraph 状态更新机制

支付节点写入“扣款成功”，发放节点写入“发放为空”。为什么在执行结束后只能看到最后一句？得先问清楚这个字段表达的是**当前状态**，还是**历次发生的事件**。

## 每个字段都有自己的更新规则

Reducer 接受旧值和新值，返回要留下的值。普通字段每次赋值覆盖旧值。`Annotated[list[str], add]` 给列表附上合并规则，`operator.add` 对两个列表执行拼接。

| 时刻 | 本次 status | 本次 log | 合并完成后的 log |
|---|---|---|---|
| 初始 | new | 创建 | 创建 |
| pay 完成 | paid | 扣款成功 | 创建、扣款成功 |
| check 完成 | empty | 发放为空 | 创建、扣款成功、发放为空 |

## 看一段完整代码

节点里没有手动复制历史日志。图知道怎样合并每一次小更新。

<<< @/../examples/agent_labs/a11_state.py [agent_labs/a11_state.py]

```text
{'status': 'empty', 'log': ['创建', '扣款成功', '发放为空']}
```

两类字段可以同时出现。当前状态只留最后一个，日志全部保留。若拿掉 `Annotated`，log 的类型仍是列表，更新语义却变成覆盖。

## 三种常见的重复来源

- 已经配置 add，又把 `s["log"] + ["新记录"]` 作为增量返回，旧历史会重复拼接。
- 同一业务事件被投递两次，普通列表拼接不会按事件编号去重。
- 把所有消息都当作普通列表。涉及按 ID 替换消息时，查看 [MessagesState 的例子](./history)。

还要注意，局部更新作用于图的顶层字段。如果 `facts` 是普通字典，写入 `{"facts":{"delivery":"empty"}}` 会替换整个 facts。需要显式合并或为它定义合适的更新策略。

试着切换下面的合并方式。

<AgentLab mode="state" />

::: details 自测 · 为什么不能把 status 也用字符串相加？
最终会得到 newpaidempty，无法再用等值判断当前状态。历史应进日志，当前状态应有独立的有限取值。
:::

::: details 面试追问 · 并行写入都用了 add 就安全了吗？
它能合并列表，却不能自动确定业务先后与去重。对顺序敏感的输出需记录稳定序号，并在汇合后按约定整理。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a11_state.py`。把 log 的类型换成 `list[str]`，再恢复 add，并试着让 pay 同时返回旧日志。

::: details 展开参考解法与验收结果
覆盖版只剩发放为空。第二次把 pay 的 log 改为 `s["log"] + ["扣款成功"]`，最终“创建”出现两次。去掉旧日志就能恢复正确结果。
:::

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [用 Graph API 构图](https://docs.langchain.com/oss/python/langgraph/use-graph-api)
