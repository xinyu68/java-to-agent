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

::: details 仅修改提示词能修好吗？
工具已经抹去了成功与失败的区别。除非还有可信的旁路信息，否则提示词无法恢复丢失的事实。
:::

::: details 出了错误该保留哪些排查材料？
保留脱敏任务编号、节点、工具状态、证据版本、首次偏离点和修复前后测试。避免把完整订单或敏感对话放进共享记录。
:::

## 上游返回 200 却不能执行，怎样回放

模型服务发来一个看似完整的 query_payment，响应状态却是 incomplete。如果只从输出中找到第一个函数名就执行，会把中断的回答当成授权动作。另一个常见问题是 arguments 只有半个左花括号，直接解析会抛出异常。

<<< @/../examples/agent/selection.py [agent/selection.py · 两个入口共用的检查]

`try_agent_failures.py` 让本机 OpenAI SDK 读取合成 HTTP 响应，走和 `try_agent.py` 相同的选择器，不调用付费服务。

```text
ok query_payment
partial stop
broken stop
extra stop
wrong stop
```

- partial 保留完整函数名，只把顶层状态换成未完成。不能只看函数看起来是否合理。
- broken 是损坏的 JSON。extra 的 JSON 可解析，却夹带了本来不许模型传的 owner。
- wrong 提议写操作。它不在本轮允许集合里。另有测试覆盖拒答和重复调用。

在真实环境先记录模型修订、协议、终止原因、候选工具名、响应项目类型和失败阶段。用虚构值重建最小样本，保留字段形状和顺序，去掉凭据、私有正文和订单信息。先在回放里复现，再决定是否需要重新发起模型请求。这里的检查只适用于本篇**无参数单次读取**。有参数的工具需换成自身的严格 Schema。

## 在数据转换前保留超时

下面这一步只负责解释发放系统的观察。付款已确认、订单为普通商品、规则有效且已超期是本例的前提。

```python
def route(result):
    return {"empty": "review", "sent": "delivered"}.get(result, "unknown")

for value in ("empty", "timeout", "sent"):
    print(value, route(value))
```

```text
empty review
timeout unknown
sent delivered
```

超时和未识别的状态都保留未知。如果适配器先把它们压成一个空列表，后面的判断已经无法还原差别。

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [故障处理](https://docs.langchain.com/oss/python/langgraph/fault-tolerance) · [轨迹评估](https://docs.langchain.com/langsmith/trajectory-evals)
