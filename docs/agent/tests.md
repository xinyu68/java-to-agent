# Agent 单元测试与集成测试

某次模型提议直接建单，服务返回“已停止”。这句回复听起来没问题，但如果工单已经写入，系统依旧失败。测试要检查外部动作和持久状态，不能只匹配答案文本。

## 把不确定性放在可替换的位置

| 测试层次 | 替换什么 | 核实什么 |
|---|---|---|
| 函数 | 输入一份固定的工具观察 | 超时保持未知、15 分钟边界 |
| 图 | 模型选择器或外部写入 | 哪些节点被执行，动作是否合法 |
| HTTP | 临时数据库、课堂身份 | 状态码、事件顺序、归属 |
| 真实模型对照 | 仅使用可公开的固定样本 | 不同表达下动作是否仍合理 |

`build(saver, path, choose, writer)` 允许注入选择器与工单写入函数。首轮允许的工具只有 `query_order`。这里注入一个始终要求创建工单的错误提议，观察真实图怎样拒绝它。

## 断言哪些事情没有发生

<<< @/../examples/agent_labs/a25_tests.py [agent_labs/a25_tests.py]

```text
非法提议被拦截，工具和写入都未发生
```

`Mock(return_value=...)` 让每次选择返回固定名称。`assert_called_once_with` 同时验证调用次数和当时提供的候选范围。`assert_not_called` 检查外部写入次数。最后的空 facts 和 blocked 证明没有接受这次提议。

## 在 PyCharm 看完整测试

打开 `tests/test_agent.py`，单击具体函数旁边的运行按钮。先看 `test_timeout` 如何验收业务状态，再看 `test_concurrent_resume` 同时提交两次审批。后者应该有一次 200 和一次 409，哪一条先完成不重要。

测试替身可以稳定制造错误条件。真实生成受到模型、提示词和工具描述影响，另用固定数据、明确预算和可追溯版本验证，不要让普通单元测试要求付费密钥。

::: details 自测 · 把整个 graph.invoke 都 Mock 了，能证明图拦住危险动作吗？
不能。替换整个图后，负责校验和路由的代码根本没有执行。只替换产生不确定输入的组件。
:::

::: details 面试追问 · 怎样验证偶发的写入后故障？
注入一个先真实落入临时库、再抛出异常的 writer。重建图并恢复待执行节点，最后查数据库行数。对应测试是 test_crash_after_commit。
:::

## 三种“查询失败”应留下不同轨迹

打开 `tests/test_agent_runtime.py`，给 test_timeout_budget_and_retry 的断言打断点。测试让工具等待一个永远不触发的 Event。这样可以明确控制哪一个时限先到，避免把运行机器的速度当成业务预期。

| 总时限与单步时限 | 轨迹末尾 | 调用次数 |
|---|---|---:|
| 总计 40 毫秒，单步 1 秒 | deadline | 1 |
| 总计 2 秒，单步 20 毫秒 | 第二个 read_timeout | 2 |
| 同上，额外限制只能读一次 | 第一个 read_timeout，状态 budget | 1 |

把第三组的 max_reads 改成 2，最终应该得到 unknown。若读取失败时又把次数加回来，第三组就错误地变成了两次尝试。对测试而言，返回值、已经发生的动作和明确禁止的动作都要核对。

::: details 为什么不写断言“运行耗时正好为 40 毫秒”？
超时触发会安排取消，协程还需要调度和清理。使用事件顺序、调用次数和终态做核心断言。在集成层另设宽松的测试超时，防止程序永久挂起。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a25_tests.py`。把非法工具改为 `query_order`，思考为什么第一条断言会失败。

::: details 展开参考解法与验收结果
第一次读取成功后选择器还会被调用。第二轮不能再重复查询订单，因此仍会阻断，但 facts 已有订单信息。检查 `choose.call_count == 2`，并验证 writer 仍未执行。
:::

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [测试替身](https://docs.langchain.com/oss/python/langchain/test/unit-testing) · [LangGraph 测试](https://docs.langchain.com/oss/python/langgraph/test) · [Agent 测试](https://docs.langchain.com/oss/python/langchain/test)
