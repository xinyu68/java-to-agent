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
| `clause` | `search` | 生成并验证引用 |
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

<<< @/../examples/reconcile/agent.py#edges

`compile(checkpointer=saver)` 把规则编译成可运行的图，并让每次推进拥有可保存的状态。入口为每个调查生成随机任务号，同时作为 `configurable.thread_id`。同一订单允许多次调查，不能只用订单号做线程标识，否则重查 10:12 的结果可能污染 10:05 的历史。

<<< @/../examples/reconcile/agent.py#start

这里读取的是配套版本默认返回字典中的 `__interrupt__`。只有在图执行完或正常中断后才构造任务结果。节点抛出的未处理异常需要调用方处理，不能直接记为 `DONE`。除最多两次流水读取外，本例还设置了 16 步图递归上限，避免接错边时持续循环。

## 在 PyCharm 查看两条轨迹

在配套工程根目录新建 `exercise_19.py`。先把断点放在 `read` 最后一行，再放在 `ledger.compare` 中判断 `timeout` 的那一行。

```python [exercise_19.py]
from pathlib import Path
from tempfile import TemporaryDirectory

from reconcile import agent, ledger

with TemporaryDirectory() as folder:
    db = Path(folder) / "graph.db"
    ledger.seed(db)
    for fault in ("", "timeout"):
        steps = []
        task = agent.investigate(db, "REC-017", fault=fault, on_step=steps.append)
        print(" → ".join(steps))
        print(task["rule"], task["facts"]["business_cents"])
```

```text [离线输出]
account → business → compare:wait → rules → report:offline → DONE
R02-v1 0
account → business → business_unknown → compare:unknown → rules → report:offline → WAITING_REVIEW
R05-v1 None
```

`on_step` 给前端的是人工选出的进度事件。内部的 `plan` 没有单独发事件，所以事件数不会等于图执行的节点数。遇到 `business_unknown` 时先看业务适配器和返回范围，看到 `missing_rule` 时检查检索与版本。

最后还有一处时间顺序值得调试。程序先将终态写进轨迹，提交任务表，再对外通知 `DONE` 或 `WAITING_REVIEW`。如果先发出事件，页面收到通知就打开详情，可能在数据库提交前读到空结果。`test_terminal_event_after_commit` 在回调中立刻重新查询任务，用来防止这个时序错误。

::: details 自测 · 为什么业务查询失败后仍然要保留账户侧的读取？
复核人员仍需要确认已知证据。即使先查业务并超时，`business` 这个键已经存在，下一次只能选择剩余的账户查询。两侧都尝试过以后，已知 TX-10086 被保留，业务结果仍是未知。
:::

::: details 动手题与参考解法 · 让业务查询最先超时
把脚本中 `investigate` 的参数改为 `question="何时到账", fault="timeout"`，并去掉外层循环。追加以下断言。

```python
assert steps[:3] == ["business", "business_unknown", "account"]
assert task["evidence"] == ["TX-10086"]
assert task["status"] == "unknown"
assert task["state"] == "WAITING_REVIEW"
```

如果第一个断言失败，先看问题文本是否触发了离线选择器。如果证据丢失，再检查 `read` 返回的字典是否保留上一次观察。
:::

延伸阅读 · [LangGraph 的持久化模型](https://docs.langchain.com/oss/python/langgraph/persistence) · [下一章用新进程恢复](./resume)

**构建能够自主调查的 Agent · 19 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
