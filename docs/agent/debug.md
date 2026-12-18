# Agent 常见问题与排查

告警显示，发放接口一变慢，异常工单数就增加。先保留同一个订单时间和规则版本，把成功为空与请求超时分别送入程序。找到第一处把两种输入变成同一个值的地方。

## 往往问题出在工具适配层

下面故意重现一个缺陷。`broken` 把 empty 和 timeout 都转换成空列表。之后无论模型还是规则代码都无法从空列表还原请求是否成功。对照组调用本篇 `baseline`，它保留原始状态，再决定是否需要检索。

| 条件 | A17 | T30 |
|---|---|---|
| 扣款 | 成功 | 成功 |
| 查询时刻 | 10:20 | 10:20 |
| 发放查询 | 成功但无记录 | 超时 |
| 预期 | 待复核 | 未知 |

## 先定位最早的分歧

<<< @/../examples/agent_labs/a27_debug.py [agent_labs/a27_debug.py]

```text
A17 empty 旧 review 修复后 review
轨迹 ['query_order', 'query_payment', 'query_delivery', 'search_rules']
T30 timeout 旧 review 修复后 unknown
轨迹 ['query_order', 'query_payment', 'query_delivery']
```

A17 的输出看不出问题。T30 在旧逻辑里同样转入 review，修复后在发放查询处停止。少了一次查规则正是这条路径的预期行为。真实业务应继续保留请求编号，方便后续核实。

## 常见故障速查

| 表象 | 先看什么 | 验证点 |
|---|---|---|
| 工具执行不停 | 每轮 facts 的键和动作参数 | 是否覆盖了历史、重复相同请求 |
| 普通订单套用预售规则 | 身份、日期、召回片段与条款编号 | 检索错误还是选错证据 |
| 重启后审批消失 | 线程号、库位置、interrupts | 是否连到新库或内存保存器 |
| 恢复后重复建单 | 上一次提交点与幂等键 | 重试是否沿用同一业务意图 |
| 聊天出现他人订单 | 授权主体、线程归属与缓存键 | 同时验证读取、修改与事件入口 |

修复顺序是先冻结失败样本、复现错误，再只改造成信息丢失的地方。用一个正例和一个反例验证，最后重新运行跨用户与审批回归。

::: details 自测 · 仅修改提示词能修好吗？
工具已经抹去了成功与失败的区别。除非还有可信的旁路信息，否则提示词无法恢复丢失的事实。
:::

::: details 面试追问 · 出了错误该保留哪些排查材料？
保留脱敏任务编号、节点、工具状态、证据版本、首次偏离点和修复前后测试。避免把完整订单或敏感对话放进共享记录。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a27_debug.py`。先把 `broken` 中的 timeout 单独分支为 unknown，再给两种输入加断言。

::: details 展开参考解法与验收结果
在转列表前加 `if result == "timeout": return "unknown"`。断言 `broken("timeout") == "unknown"`、`broken("empty") == "review"`。这只修复当前两种 10:20 输入，完整判断仍需要时间、类型和规则。
:::

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [故障处理](https://docs.langchain.com/oss/python/langgraph/fault-tolerance) · [轨迹评估](https://docs.langchain.com/langsmith/trajectory-evals)
