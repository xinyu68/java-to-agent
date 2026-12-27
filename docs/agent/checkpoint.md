# Checkpoint 与状态持久化

服务重启后仍然要知道“这笔订单查到哪里了”。只存最终答案不够，还要保存当前字段和下一步工作的线索。LangGraph 把执行进度保存为一系列检查点，按线程组织。

## 认清三个标识

| 标识 | 示例 | 解决的问题 |
|---|---|---|
| 业务订单号 | A17 | 在调查什么 |
| `thread_id` | t1 | 要继续哪次调查 |
| `checkpoint_id` | 运行时分配 | 要查看线程的哪个历史位置 |

同一订单可以有不同调查。不要把可猜测的订单号当作访问凭证。服务端应先验证任务归属，再允许查看状态。检查点按执行步保存，同一步里的并行节点不必各自对应一条完整快照。

## 一次调用究竟留下了什么

用 Java 写审批流时，可以把一行任务的业务字段、下一步和待处理项存到数据库。服务重启后读这行记录就能重建页面，无须再次调用支付接口。LangGraph 的 `get_state(cfg)` 返回一份快照，可以先关注三个属性。

| 属性 | 问它什么 | 误判的代价 |
|---|---|---|
| `values` | 到目前为止已经保存了哪些字段 | 用界面的旧内容覆盖最新事实 |
| `next` | 准备执行哪些节点 | 把暂停误当成完成 |
| `interrupts` | 是否有等待外部输入的动态中断 | 对一个普通执行断点提交业务批准 |

**线程**在这里表示一条由 thread_id 标识的执行历史，与 Java 的工作线程无关。多次请求可以落在不同工作线程上，只要它们能找到同一份持久化状态。

## 关闭连接后，怎样区分没开始、已结束和等审批？

下面的[配套示例](../reference#agent)把三个任务存进同一个临时 SQLite 文件，再查询一个从未创建过的编号。四个编号都走同一份图定义。

```text
开始 → inc（count 加 1）→ manual 为 False → 结束
                        → manual 为 True  → review（等待外部输入）
```

1. t0 特意设置 `interrupt_before=["inc"]`。这是一处调试断点，保存进度时 inc 还没有执行。
2. t1 的 count 从 0 开始，不需要复核，应该顺利结束。
3. t2 也从 0 开始，进入 review 时执行 `interrupt("是否完成复核？")`。它会留下待回复的问题，这一章只读取，下一章再学习如何回答。
4. t3 从未发起。猜猜它和 t1 都会在哪个字段上返回空值。

`agent_labs/a17_checkpoint.py` 的第一段 `with` 写入同一个临时文件，第二段新开连接，重新编译图，只调用 `get_state`。`visits` 记录 Python 节点函数实际进入次数，独立于保存的 count。

<<< @/../examples/agent_labs/a17_checkpoint.py [agent_labs/a17_checkpoint.py]

```text
t0 {'count': 0, 'manual': False} ('inc',) False
t1 {'count': 1, 'manual': False} () False
t2 {'count': 1, 'manual': True} ('review',) True
t3 {} () False
节点进入次数 3 -> 3
```

每行依次打印线程、values、next、是否有动态中断。t1 和 t3 的 next 都是空元组。t1 有业务字段，t3 没有，因此本例不能只用 `if not snap.next` 认定调查成功。t0 和 t2 都有下一步，仅 t2 在等人的回复。`("review",)` 末尾的逗号表示一个元素的元组。

节点进入记录始终是 `["inc", "inc", "review"]`。读取 t2 时，`snap.interrupts[0].value` 保存了等待回复的问题。重复读状态也没有第四次进入节点。若把读取误写成带初始状态的 `invoke`，就会开始新的执行。

::: details t2 如果不需要人工复核，哪些地方会变？
当 t2 的 `manual=False`，它的 count 仍为 1，`next` 与 `interrupts` 则都为空。t0 依然暂停在计数之前，两个实际执行过计数的任务各进入一次 inc，合计两次。查询前后都会是 2。
:::

::: details 使用相同 thread_id 就一定能恢复吗？
还要使用同一份可访问的存储、对应命名空间和兼容的图定义。内存保存器随进程退出而消失。
:::

::: details 状态里可以存任意 Python 实例吗？
优先保存简单可序列化值。数据库连接和模型客户端在运行环境创建。升级状态结构前应验证旧快照可读，并限制对存储的写权限。
:::

## 同一个聊天室可以有两份等待中的快照吗

可以。`session7-v1` 和 `session7-v2` 是两个不同的 `thread_id`，都能存有中断。假如 A17、A18 都已超过宽限期，分别调用 `get_state` 都能看见等待审批的记录。**能找到快照只回答从哪里继续。** 要决定此刻能不能继续，还需要一张记录当前目标的业务表。

| 请求携带的任务号 | 业务表指向 | 图里的状态 | 本例怎样处理 |
|---|---|---|---|
| session7-v1 | session7-v2 | 等待审批 | 旧请求失效，不唤醒图 |
| session7-v2 | session7-v2 | 等待审批 | 把当前决定交给恢复点 |
| session7-v2 | session7-v2 | 已经结束 | 读取既有结果，不再次提交 |

这是“一次只处理当前选中的订单”的业务约定。若产品允许同时申请两张工单，应该按独立申请编号管理各自的当前版本，不能用聊天窗口最后一次选择覆盖所有请求。

## 根据快照选择下一步

下面是后续两章的查询表。当前只要会识别哪种情况可以直接展示、哪种需要新的输入即可。

| 快照 | 正确动作 | 如果选错 |
|---|---|---|
| 有复核中断 | 核对人和任务后传 `Command(resume=...)` | 重新传初始问题可能产生另一轮调查 |
| 没有中断，next 是 ticket，已确认故障原因 | 检查外部回执后同线程 `invoke(None, cfg)` | 再传批准会混淆业务决定和节点重试 |
| next 为空，终态 ticketed | 返回当前结果 | 重启一次无意义的业务动作 |
| 查不到记录 | 检查库位置、线程归属、过期时间 | 不应自动猜测某笔订单最近的线程 |

调试时在 `tests/test_agent.py` 的 test_crash_after_commit 中断在重启后的断言处。对同一 cfg 取 `list(app.get_state_history(cfg))`，比较最新快照与前一条。历史用于定位，直接拿旧 checkpoint 继续运行会重放后面的步骤，先隔离所有写操作。参见 [LangGraph 持久化](https://docs.langchain.com/oss/python/langgraph/persistence)。

## 选修 · 学完人工介入再换 PostgreSQL

这里的 `Command(resume=...)` 会在[人工介入](./approval)展开。需要 PostgreSQL 时可参考[选修环境](../reference#agent)。`verify_agent_pg.py` 使用本机临时 PostgreSQL，第一次连接执行 `setup()` 建表并停在复核，第二次连接同一个库、同一个 pg1 线程，读取中断并拒绝建单。

::: details 查看 PostgreSQL 重连代码与输出
<<< @/../examples/verify_agent_pg.py [verify_agent_pg.py]

```text
review
rejected
```

这里只替换检查点后端，工单路径仍指向临时 SQLite。单进程重连成功不能证明多实例的审批竞争、连接池或生产数据迁移已解决。
:::

**状态持久化与可靠性** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [检查点实现](https://docs.langchain.com/oss/python/langgraph/checkpointers) · [持久化](https://docs.langchain.com/oss/python/langgraph/persistence) · [Python sqlite3](https://docs.python.org/3.12/library/sqlite3.html)
