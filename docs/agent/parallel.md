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

::: details 把支付放在代码前面，发放节点就能看到支付结果吗？
不能靠注册顺序表达依赖。若发放必须看 payment，使用 pay → ship，并移除从 START 到 ship 的直连。
:::

::: details 并行查询部分失败如何处置？
保留成功侧证据，失败侧区分错误码、超时和业务空值。只有不依赖缺失信息的结论可以继续输出。
:::

## 两个节点写同一个事实字段，谁说了算？

把[按编号合并](./state)的 `State` 用在下面这张图中。两条从 START 出发的边让两个节点独立返回增量。带节点列表的边明确要求等两边都完成。`report` 仅在支付为 paid 且发放为 sent 时返回 delivered，其他情况保留 unknown。

<<< @/../examples/try_graph_merge.py#graph [try_graph_merge.py · 两端汇合]

`try_graph_merge.py` 的第二个节点依次返回发放成功、同一份付款记录、相互矛盾的付款记录。程序把键排序后打印，避免把调度次序当成业务顺序。

```text
['pay:v1', 'send:v1'] delivered
['pay:v1'] unknown
拒绝合并 同一观察编号出现冲突
```

第二次两条分支都执行了，但只拿到一份独立证据。第三次甚至无法形成可供 report 读取的一致状态，异常由调用方处理。把每个流程节点标记为“成功”后简单计数，会漏掉这两种情况。

::: details 同时有 40 条排查，每条并行查两路，连接池只有 20 条
最多会提出 80 个读取请求。假设所有请求同时到达、每个请求独占一条连接且没有其他流量，最多 20 个立即获得连接，其余要等。将等待计入总时限，并按下游可承载的并发限制任务入口。在每个任务内分别创建上限为 20 的信号量，无法限制整个进程。
:::

## 两路都已返回，为什么还不能确认发放？

汇合节点等到了两个更新，`paid/timeout` 里却只有一个可靠的业务事实。给客服看的结果应当保留已知部分，同时说明发放状态仍然未知。

```python
def report(payment, delivery):
    if delivery == "timeout":
        return f"付款 {payment}，发放状态未知"
    return f"{payment}/{delivery}"

print(report("paid", "timeout"))
print(report("paid", "sent"))
```

```text
付款 paid，发放状态未知
paid/sent
```

两次都顺利走到了汇合点。第一行还要复查发放系统，第二行已经有了发放记录。

**工作流编排与记忆管理** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [用 Graph API 构图](https://docs.langchain.com/oss/python/langgraph/use-graph-api) · [故障处理](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)
