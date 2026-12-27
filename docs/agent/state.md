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

下面的图用相同输入对比覆盖和追加。

<AgentLab mode="state" />

::: details 为什么不能把 status 也用字符串相加？
最终会得到 newpaidempty，无法再用等值判断当前状态。历史应进日志，当前状态应有独立的有限取值。
:::

::: details 并行写入都用了 add 就安全了吗？
它能合并列表，却不能自动确定业务先后与去重。对顺序敏感的输出需记录稳定序号，并在汇合后按约定整理。
:::

## 同一个事件重放两次，合并后应保留几份

假设两路都拿到了同一笔付款的同一版观察 `pay:v1`。列表相加会留下两条。用于计算“已得到几个独立证据”的字段，应按来源与版本去重。不同值却声称来自同一份观察时，需要显式暴露冲突。

<<< @/../examples/try_graph_merge.py#merge [try_graph_merge.py · 按观察编号归并]

`merge` 总是先复制旧字典。若 key 已存在且值相同，合并后的事实不变。观察编号和版本仅代表这一笔订单里的一个来源，跨任务保存时还要区分租户和资源。

| 左侧更新 | 右侧更新 | 合并结果 |
|---|---|---|
| pay:v1 为 paid | send:v1 为 sent | 两份独立事实 |
| pay:v1 为 paid | pay:v1 为 paid | 仍只有一份 |
| pay:v1 为 paid | pay:v1 为 unpaid | 拒绝本次冲突更新 |

::: details 左右两个更新调换次序，结果会变吗？
兼容的更新不论先后都得到相同的键值集合，打印时键顺序可能不同。冲突的两种顺序都要抛出 ValueError。若只用 update 覆盖，交换顺序就可能改变业务结论。`tests/test_agent_decision.py` 的 `test_merge` 覆盖这三种情况。
:::

若需要保存每次尝试的时间和耗时，另建执行事件记录。事实去重不等于删除发生过的重试。

## 为什么“创建”有时会出现两次？

假设原日志只有 `["创建"]`，本次新事件是“扣款成功”。`Annotated[list[str], add]` 告诉图，合并时把旧列表和节点返回的列表相加。

| 节点返回的 log | 框架如何合并 | 第一次合并后 |
|---|---|---|
| `["扣款成功"]` | 追加 | 创建、扣款成功 |
| `["创建", "扣款成功"]` | 追加 | 创建、创建、扣款成功 |
| `["扣款成功"]` | 去掉 add，直接覆盖 | 扣款成功 |

第二种写法在一轮内就产生重复。此时无需怀疑消息被投递了两次，检查节点有没有把旧历史也当成新增事件返回即可。

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [用 Graph API 构图](https://docs.langchain.com/oss/python/langgraph/use-graph-api)
