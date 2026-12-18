# 串行、并行与结果聚合

假设支付查询耗时 200 毫秒，发放查询耗时 300 毫秒，两者都只需要同一个已授权订单号。串行等待约 500 毫秒，并行时关键路径约 300 毫秒，实际还要加上调度、连接池排队与汇合开销。这是估算，代码没有伪造计时结果。

## 先决定能不能并行

若发放查询必须使用支付接口刚返回的流水号，两者有数据依赖，只能串行。若未付款时不应该访问发放服务，即使数据独立，也存在业务依赖。只有两种条件都满足时才值得同时读取。

## 拆开写入字段，再汇合

下例假定两侧读取均已授权。pay 和 ship 读取同一初始状态，各写自己的字段。`add_edge(["pay", "ship"], "join")` 明确要求两侧都完成。

<<< @/../examples/agent_labs/a13_parallel.py [agent_labs/a13_parallel.py]

```text
paid/timeout
```

`timeout` 是经过适配的业务观察，故意让它能到达汇合点。若节点直接抛出未处理的超时异常，程序不会自动得到这个字符串，也不会正常生成报告。

## 同一轮的写入为什么冲突

同一执行步中的节点不能依赖彼此刚写的字段。假如两个分支都试图写普通的 `report`，框架缺少合并规则，可能出现 `InvalidUpdateError`。可以像本例一样拆字段，或者用有清晰语义的 Reducer 聚合。

熟悉 `CompletableFuture.allOf` 时，可以把 join 理解成两个查询完成后的处理阶段。不过线程数、连接池大小和后端限流并不由流程图自动协调。线上应限制最大并行度，并测量一次请求放大为几次下游调用。

::: details 自测 · 把支付放在代码前面，发放节点就能看到支付结果吗？
不能靠注册顺序表达依赖。若发放必须看 payment，使用 pay → ship，并移除从 START 到 ship 的直连。
:::

::: details 面试追问 · 并行查询部分失败如何处置？
保留成功侧证据，失败侧区分错误码、超时和业务空值。只有不依赖缺失信息的结论可以继续输出。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a13_parallel.py`。让 join 遇到 `timeout` 时返回“状态未知”，其余情况按原样拼接。

::: details 展开参考解法与验收结果
将 report 的值改成条件表达式 `"状态未知" if s["delivery"] == "timeout" else s["payment"] + "/" + s["delivery"]`。改成 sent 后再测，预期 paid/sent。
:::

**工作流编排与记忆管理** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [用 Graph API 构图](https://docs.langchain.com/oss/python/langgraph/use-graph-api) · [故障处理](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)
