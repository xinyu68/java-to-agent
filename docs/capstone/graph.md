# 使用 LangGraph 编排完整排查任务

同一笔 REC-017，两次都在 10:05 发起排查。第一次业务查询成功返回了空列表，第二次请求超时。两次都没有拿到业务流水，第一条轨迹走到 `DONE`，第二条停在 `WAITING_REVIEW`。这条分叉发生在哪一步？

先沿着图走一次。每个方框只做一件事，箭头表示节点完成以后下一步允许执行什么。

```text [调查图]
START
  ↓
plan ←────────── read
  │   还缺观察 ──→ ↑
  │ 两侧均已尝试，或没有可见订单
  ↓
compare ── 需要引用 ──→ search
  │                      │
  └──────→ report ←──────┘
              │
              ├── 可直接答复 ──────→ END
              └── 需复核 ──→ review ─→ END
                               ↑
                         人工恢复前暂停
```

## 先分清节点状态和业务状态

`Case` 是图中节点共享的状态。Python 的 `TypedDict` 可以把字典中允许出现的键写清楚。`total=False` 表示在某一阶段允许部分字段还不存在。它适合描述逐步补齐的内部记录，不能代替外部输入的运行时校验。

<<< @/../examples/reconcile/agent.py#state

| 字段 | 谁产生 | 谁使用 |
|---|---|---|
| `order`、`at`、`tenant`、`day` | 入口绑定 | 读取、核对和规则检索 |
| `chosen` | `plan` | 控制进入 `read` 还是 `compare` |
| `observations` | `read` | 下一轮计划和核对 |
| `facts` | `compare` | 查规则、生成报告、判断是否复核 |
| `clause`、`extra_rule` | `search` | 主条款与按需补查的回放依据 |
| `note` | 人工恢复 `review` | 更新复核结果 |

图里的 `facts.status` 是业务结论，如 `unknown` 或 `duplicate`。对外任务的 `state` 是调查进度，如 `DONE`、`WAITING_REVIEW`、`REVIEWED`。人工留下意见后，任务进度会改变，原始业务结论不会因此自动变成 `matched`。

## 最容易丢证据的一段代码

`build` 内部的 `read` 拿到一个只读选择。`source` 是当次调查在当前租户与时刻可见的本地快照，`business` 是可选的外部读取函数，`emit` 负责报告步骤。下面这段代码决定下一轮计划能看见什么。

<<< @/../examples/reconcile/agent.py#read

首次读取账户后，字典里有 `account`。再次读取业务时，用 `{**s["observations"], key: rows}` 保留旧值并追加新键。如果只返回 `{"observations": {"business": rows}}`，之前的账户观察会被替换。接下来 `plan` 又觉得账户没查过，两次预算就耗尽了。

看一次具体变化，省略每条流水的其余字段。

```text [两次调查的状态差异]
第一次读取后  {"account": [{"tx_id": "TX-10086"}]}
业务成功查空  {"account": [{"tx_id": "TX-10086"}], "business": []}
业务请求超时  {"account": [{"tx_id": "TX-10086"}], "business": null}
```

最后两行是两条不同路径。JSON 的 `null` 对应 Python 的 `None`。`compare` 可以在合并数据时把它转成空序列，但还必须显式传入 `timeout=right is None`。否则最关键的差别就在合并时丢失了。

<ReconcileLab kind="graph" />

## 把分支写成边

`plan` 只决定下一步。`read` 执行完一定回到 `plan`。`after_compare` 在基线模式或没有可见记录时直接去 `report`，其他情况去 `search`。`after_report` 遇到需复核的业务状态或必须引用却没有有效条款时，进入 `review`。

在代码里，`add_edge("read", "plan")` 指定读完后总要回到计划节点。`add_conditional_edges("compare", after_compare)` 则会先调用判断函数，再把它返回的名字当成下一站。比如 REC-017 发生业务超时时，`compare` 先保留未知结论，`search` 查 R05，`report` 交给 `review`。

::: details 图的完整构造函数，包括读数、核对、检索、分支与中断

这段代码定义了 `build` 和它内部的节点。它属于 `reconcile.agent` 模块，依赖该模块开头导入的类型与前几章的查询、核对函数。下方的“两次调查”示例给出完整的调用入口。

<<< @/../examples/reconcile/agent.py#edges [reconcile/agent.py · build]

:::

`compile(checkpointer=saver)` 把规则编译成可运行的图，并让每次推进拥有可保存的状态。入口为每个调查生成随机任务号，同时作为 `configurable.thread_id`。同一订单允许多次调查，不能只用订单号做线程标识，否则重查 10:12 的结果可能污染 10:05 的历史。

<<< @/../examples/reconcile/agent.py#start

这里读取的是配套版本默认返回字典中的 `__interrupt__`。只有在图执行完或正常中断后才构造任务结果。节点抛出的未处理异常需要调用方处理，不能直接记为 `DONE`。除最多两次流水读取外，本例还设置了 16 步图递归上限，避免接错边时持续循环。

## 当第一次查询就失败

两次调查都遇到业务端超时。只有问题文本不同，离线选择器因此交换了查询顺序。两条路径共用同一段 `read`，这个例子能暴露“后一次写入覆盖了前一次观察”的问题。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import agent, ledger

with TemporaryDirectory() as folder:
    db = Path(folder) / "graph.db"
    ledger.seed(db)
    for question in ("查扣减", "到账"):
        row = agent.investigate(db, "REC-017", question=question, fault="timeout")
        print(row["trace"][:3])
        print(row["evidence"], row["status"], row["state"])
```

```text
['account', 'business', 'business_unknown']
['TX-10086'] unknown WAITING_REVIEW
['business', 'business_unknown', 'account']
['TX-10086'] unknown WAITING_REVIEW
```

第一行里账户记录已经拿到，写入业务失败时要保留它。第三行里业务先超时，`business_unknown` 是失败通知，不消耗第三次流水额度。图看到业务键已经存在，就转去查账户。最终两次都只掌握 TX-10086，无法计算差额。

之后两次的轨迹都接着出现 `compare:unknown → rules → report:offline → WAITING_REVIEW`。调查图的 `search` 内部还支持上一章的回放补查。这里是未知状态，读到 R05 就够了，不能按两侧已对齐处理。

延伸阅读 · [LangGraph 的持久化模型](https://docs.langchain.com/oss/python/langgraph/persistence) · [下一章用新进程恢复](./resume)

**构建能够自主调查的 Agent · 19 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
