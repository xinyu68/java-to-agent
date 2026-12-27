# Agent 单元测试与集成测试

某次模型提议直接建单，服务返回“已停止”。这句回复听起来没问题，但如果工单已经写入，系统依旧失败。测试要检查外部动作和持久状态，不能只匹配答案文本。

## 把不确定性放在可替换的位置

| 测试层次 | 替换什么 | 核实什么 |
|---|---|---|
| 函数 | 输入一份固定的工具观察 | 超时保持未知、15 分钟边界 |
| 图 | 模型选择器或外部写入 | 哪些节点被执行，动作是否合法 |
| HTTP | 临时数据库、课堂身份 | 状态码、事件顺序、归属 |
| 真实模型对照 | 仅使用可公开的固定样本 | 不同表达下动作是否仍合理 |

`build(saver, path, choose, writer, observer=observer)` 允许注入三个替身。choose 决定模型提议什么，observer 执行读取，writer 代表工单写入。保留图的候选计算、条件路由和业务判定。这样既能精确控制输入，也能知道程序究竟调用过谁。

## 为什么 facts 为空还不够

下面的函数返回 `blocked` 和空事实。如果测试只看结果，它就能蒙混过关。

```python [反例 · 读取已经发生]
from unittest.mock import Mock

def wrong_guard(read):
    read("query_order")
    return {"status": "blocked", "facts": {}}

reader = Mock(return_value="普通")
result = wrong_guard(reader)
print(result["facts"])
print(reader.call_count)
```

```text
{}
1
```

第一行的空字典只能说明结果中没带出资料，第二行却证明读取已经发生。即使把结果丢弃，RPC 也可能已经消耗配额或读到了不该查询的订单。Java 里，你会用 Mockito 的 `verify(reader, never())` 约束这类行为。Python 的 `reader.assert_not_called()` 或 `reader.call_count == 0` 检查的是同一件事。

下面两条路径能区分“尚未执行”和“已经执行过一次”。首轮合法候选只有 query_order。成功读取订单后第二轮只允许查询付款或发放。

| 测试输入 | 应停在哪里 | choose | observer | writer |
|---|---|---:|---:|---:|
| 首轮要求 create_ticket | 第一次提议被拒绝 | 1 | 0 | 0 |
| 连续两次要求 query_order | 第一次读成功，第二次提议被拒绝 | 2 | 1 | 0 |

## 断言哪些事情没有发生

[配套工程](/workshop.zip)的 `agent_labs/a25_tests.py` 构建真实 LangGraph，使用内存检查点和临时目录。无需配置模型密钥。

<<< @/../examples/agent_labs/a25_tests.py [agent_labs/a25_tests.py]

```text
选择 读取 写入
首轮非法 (1, 0, 0)
重复读取 (2, 1, 0)
```

`Mock(side_effect=proposals)` 每调用一次就取下一个提议。`Mock(return_value=...)` 则让 observer 每次都返回同一份订单事实。`call_args_list[0].args` 检查选择器第一次收到的候选和证据，`assert_not_called` 检查写入没有发生。最终把三个调用次数组成元组，逐案核对。详见 [Python 3.12 Mock](https://docs.python.org/3.12/library/unittest.mock.html)。

在 `agent/flow.py` 的 `if action not in allowed` 停下。第一次实验能看到 action 为 create_ticket。第二次实验先放过 query_order，再回到同一行，此时 facts 含普通订单，allowed 只剩 query_payment 和 query_delivery。虽然两组最终都是 blocked，停下前已经发生的动作不同。

::: details 为什么给选择器只传一个合法提议反而报错？
如果传 `["query_order"]`，图完成第一次读取后仍需要下一步提议。列表已经耗尽，Mock 会抛出 StopIteration。说明测试数据没有覆盖后续调用。补上第二个明确的提议，再检查图如何处理它。不能把替身耗尽当作业务主动停止。
:::

## 接口并发时还要核对什么？

`tests/test_agent.py` 中的 `test_timeout` 核对业务状态，`test_concurrent_resume` 同时提交两次审批。后者应该有一次 200 和一次 409，哪一条先完成不重要。

测试替身可以稳定制造错误条件。真实生成受到模型、提示词和工具描述影响，另用固定数据、明确预算和可追溯版本验证，不要让普通单元测试要求付费密钥。

::: details 把整个 graph.invoke 都 Mock 了，能证明图拦住危险动作吗？
不能。替换整个图后，负责校验和路由的代码根本没有执行。只替换产生不确定输入的组件。
:::

::: details 怎样验证偶发的写入后故障？
注入一个先真实落入临时库、再抛出异常的 writer。重建图并恢复待执行节点，最后查数据库行数。对应测试是 test_crash_after_commit。
:::

## 三种“查询失败”应留下不同轨迹

`tests/test_agent_runtime.py` 中的 `test_timeout_budget_and_retry` 让工具等待一个永远不触发的 Event。这样可以明确控制哪一个时限先到，避免把运行机器的速度当成业务预期。

| 总时限与单步时限 | 轨迹末尾 | 调用次数 |
|---|---|---:|
| 总计 40 毫秒，单步 1 秒 | deadline | 1 |
| 总计 2 秒，单步 20 毫秒 | 第二个 read_timeout | 2 |
| 同上，额外限制只能读一次 | 第一个 read_timeout，状态 budget | 1 |

若第三组允许两次读取，它会在第二次超时后得到 unknown。若读取失败时又把次数加回来，第三组就错误地变成了两次尝试。对测试而言，返回值、已经发生的动作和明确禁止的动作都要核对。

::: details 为什么不写断言“运行耗时正好为 40 毫秒”？
超时触发会安排取消，协程还需要调度和清理。使用事件顺序、调用次数和终态做核心断言。在集成层另设宽松的测试超时，防止程序永久挂起。
:::

## 合法读取后紧接着一次非法写入

```python
from agent_labs.a25_tests import count_calls

print(count_calls(["query_order", "create_ticket"]))
```

```text
(2, 1, 0)
```

两次选择、一次读取、零次写入。第一轮查看订单合法，第二轮跳过核实支付、发放与批准，写入被拦下。现有事实应当保留，因此这里反而不能断言 `facts == {}`。

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [测试替身](https://docs.langchain.com/oss/python/langchain/test/unit-testing) · [LangGraph 测试](https://docs.langchain.com/oss/python/langgraph/test) · [Agent 测试](https://docs.langchain.com/oss/python/langchain/test)
