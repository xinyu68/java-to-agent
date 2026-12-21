# Checkpoint 与状态持久化

服务重启后仍然要知道“这笔订单查到哪里了”。只存最终答案不够，还要保存当前字段和下一步工作的线索。LangGraph 把执行进度保存为一系列检查点，按线程组织。

## 认清三个标识

| 标识 | 示例 | 解决的问题 |
|---|---|---|
| 业务订单号 | A17 | 在调查什么 |
| `thread_id` | t1 | 要继续哪次调查 |
| `checkpoint_id` | 运行时分配 | 要查看线程的哪个历史位置 |

同一订单可以有不同调查。不要把可猜测的订单号当作访问凭证。服务端应先验证任务归属，再允许查看状态。检查点按执行步保存，同一步里的并行节点不必各自对应一条完整快照。

## 关闭连接再读一次

本地安装 `langgraph-checkpoint-sqlite` 后可使用 `SqliteSaver`。例子编译两次，第一次把 count 从 0 改为 1，第二次只读进度。

<<< @/../examples/agent_labs/a17_checkpoint.py [agent_labs/a17_checkpoint.py]

```text
{'count': 1}
{'count': 1}
{}
```

第二次编译没有重新运行 inc。`get_state(cfg).values` 读到保存的 1。另一线程得到空字典。想看后续调度则查看快照的 `next`，检查人工挂起可读 `interrupts`。

## 换成 PostgreSQL

本地单进程练习用 SQLite 足够。需要共享数据库时应重新评估连接池、迁移、并发控制和存储成本。以下是独立的 PostgreSQL 对照，使用可选依赖和临时数据库。第一次连接执行 `setup()` 创建检查点表，第二次重新连接后拒绝建单。

<<< @/../examples/verify_agent_pg.py [verify_agent_pg.py]

```text
review
rejected
```

按[实验环境](../reference#agent)安装选修依赖后再运行。这个对照只替换检查点后端，没有测试多实例并发或生产数据库迁移。

::: details 自测 · 使用相同 thread_id 就一定能恢复吗？
还要使用同一份可访问的存储、对应命名空间和兼容的图定义。内存保存器随进程退出而消失。
:::

::: details 面试追问 · 状态里可以存任意 Python 实例吗？
优先保存简单可序列化值。数据库连接和模型客户端在运行环境创建。升级状态结构前应验证旧快照可读，并限制对存储的写权限。
:::

## 选对恢复入口，避免重跑第一步

假设浏览器刷新后保留的是业务任务号，数据库里已有同一线程的快照。先调用 `graph.get_state(config(task))`，观察三个字段。`values` 是已写入的业务事实，`next` 是调度器之后打算运行的节点，`interrupts` 表示需要外部输入的中断。

| 快照 | 正确动作 | 如果选错 |
|---|---|---|
| 有复核中断 | 核对人和任务后传 `Command(resume=...)` | 重新传初始问题可能产生另一轮调查 |
| 没有中断，next 是 ticket，已确认故障原因 | 检查外部回执后同线程 `invoke(None, cfg)` | 再传批准会混淆业务决定和节点重试 |
| next 为空，终态 ticketed | 返回当前结果 | 重启一次无意义的业务动作 |
| 查不到记录 | 检查库位置、线程归属、过期时间 | 不应自动猜测某笔订单最近的线程 |

调试时在 `tests/test_agent.py` 的 test_crash_after_commit 中断在重启后的断言处。对同一 cfg 取 `list(app.get_state_history(cfg))`，比较最新快照与前一条。历史用于定位，直接拿旧 checkpoint 继续运行会重放后面的步骤，先隔离所有写操作。参见 [LangGraph 持久化](https://docs.langchain.com/oss/python/langgraph/persistence)。

## 自己动手

在 PyCharm 中运行 `agent_labs/a17_checkpoint.py`。在第二次连接中打印 `graph.get_state(cfg).next`，再把线程名改成 `a18`。

::: details 展开参考解法与验收结果
初次运行已经完成，next 应为空元组。新线程的 values 为空。注意临时目录退出会清理整个实验库，重新运行脚本会建立新库。
:::

**状态持久化与可靠性** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [检查点实现](https://docs.langchain.com/oss/python/langgraph/checkpointers) · [持久化](https://docs.langchain.com/oss/python/langgraph/persistence) · [Python sqlite3](https://docs.python.org/3.12/library/sqlite3.html)
