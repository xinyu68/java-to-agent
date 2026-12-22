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

## 先预测三个任务，再关闭连接

在 PyCharm 用 Python 3.12 打开 [配套工程](/workshop.zip)中的 `document-workshop`，按[实验环境](../reference#agent)准备 SQLite 检查点依赖。先只看这张图的业务逻辑。

```text
开始 → inc（count 加 1）→ manual 为 False → 结束
                        → manual 为 True  → review（等待外部输入）
```

1. t0 特意设置 `interrupt_before=["inc"]`。这是一处调试断点，保存进度时 inc 还没有执行。
2. t1 的 count 从 0 开始，不需要复核，应该顺利结束。
3. t2 也从 0 开始，进入 review 时执行 `interrupt("是否完成复核？")`。它会留下待回复的问题，这一章只读取，下一章再学习如何回答。
4. t3 从未发起。猜猜它和 t1 都会在哪个字段上返回空值。

右键运行 `agent_labs/a17_checkpoint.py`。第一段 `with` 写入同一个临时文件，第二段新开连接，重新编译图，只调用 `get_state`。`visits` 记录 Python 节点函数实际进入次数，独立于保存的 count。

<<< @/../examples/agent_labs/a17_checkpoint.py [agent_labs/a17_checkpoint.py]

```text
t0 {'count': 0, 'manual': False} ('inc',) False
t1 {'count': 1, 'manual': False} () False
t2 {'count': 1, 'manual': True} ('review',) True
t3 {} () False
节点进入次数 3 -> 3
```

每行依次打印线程、values、next、是否有动态中断。t1 和 t3 的 next 都是空元组。t1 有业务字段，t3 没有，因此本例不能只用 `if not snap.next` 认定调查成功。t0 和 t2 都有下一步，仅 t2 在等人的回复。`("review",)` 末尾的逗号表示一个元素的元组。

在 `snap = graph.get_state(config(task))` 打断点。第一次停下时，`visits` 应为 `["inc", "inc", "review"]`。到 t2 时，在调试器求值框输入 `snap.interrupts[0].value`，可以读到那句复核问题。即使再读一遍，列表长度仍为 3。若把读取误写成传初值的 `invoke`，你就请求了新的执行。

::: details 练习 · 能让 t2 直接完成，同时保留 t0 吗？
只改 t2 的 `manual` 为 False。t2 的 count 仍为 1，next 为空，interrupts 也为空。两次打印的进入次数都变为 2，原脚本末尾的 `== 3` 断言会按预期失败。把断言改为 `before == len(visits) == 2`，确认两次查询之间没有执行节点。恢复练习前的输入与断言。退出临时目录后文件会被清理，下次运行会建立新库。
:::

::: details 自测 · 使用相同 thread_id 就一定能恢复吗？
还要使用同一份可访问的存储、对应命名空间和兼容的图定义。内存保存器随进程退出而消失。
:::

::: details 面试追问 · 状态里可以存任意 Python 实例吗？
优先保存简单可序列化值。数据库连接和模型客户端在运行环境创建。升级状态结构前应验证旧快照可读，并限制对存储的写权限。
:::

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

先继续[人工介入](./approval)。理解 `Command(resume=...)` 后再回来，按[实验环境](../reference#agent)准备可选依赖。右键运行 `verify_agent_pg.py`，脚本使用本机临时 PostgreSQL，第一次连接执行 `setup()` 建表并停在复核，第二次连接同一个库、同一个 pg1 线程，读取中断并拒绝建单。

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
