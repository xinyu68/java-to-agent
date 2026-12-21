<script setup>
import AgentLab from '../.vitepress/theme/AgentLab.vue'
</script>

# Agent 故障恢复

只在同一函数里暂停和继续，无法证明进程崩溃后能恢复。我们让两个独立的 Python 进程先后运行，前一个完全退出，后一个只拿到数据库路径和同一个任务号。

## 先区分三种停止

| 状态 | 如何辨认 | 下一步 |
|---|---|---|
| 等人处理 | 快照有待处理的 interrupts | 鉴权后提交恢复决定 |
| 节点失败 | 调用抛错，检查任务错误及 next | 修复原因后从失败位置继续 |
| 正常结束 | 无待办且已得到业务终态 | 查询结果，不再重复执行 |

本例 `initial("t1","alice","A17",20)` 构造 10:20 的普通订单。`build` 绑定检查点保存器和模拟工单库，`config` 把 t1 放进 `thread_id`。前四次只读动作已经确认扣款、未发放和有效条款 A1。完整图在[实战](./workshop)。

## 一次点击，启动两个子进程

`sys.executable` 沿用当前 PyCharm 解释器。脚本从自身位置定位工程，不需要手动切换目录。

<<< @/../examples/agent_labs/a19_recovery.py [agent_labs/a19_recovery.py]

```text
start review
resume ticketed
```

第一次停在 review。父进程等它退出再启动第二次。第二次先断言 `interrupts` 非空，随后同意建单。把第一阶段改成 10:05 会直接得到 wait，第二次没有审批可处理，这正是断言的意义。

## 节点报错时怎样续跑

若工单已经写入，但 ticket 节点在返回前抛错，先核实业务写入和待执行节点。此时审批已经完成，不要再提交批准。对应的测试 `test_crash_after_commit` 重建图，检查 `next == ("ticket",)`，然后调用 `app.invoke(None, cfg)` 继续待执行工作。重放仍有可能再次尝试插入，去重见[下一章](./idempotency)。

对于暂时性网络错误可以设置有限次数的 RetryPolicy。非法参数、业务拒绝不适合原样重试。下面的实验用已验证的任务结果模拟重启过程。

<AgentLab mode="recovery" />

::: details 自测 · 只把第一阶段的 Python 字典传给第二阶段，够不够？
它可能只有业务数据，没有挂起位置、执行版本和待处理任务。恢复要依赖兼容的图与持久化检查点。
:::

::: details 面试追问 · 代码发布改了节点名，旧任务怎么办？
保留旧节点或路由兼容层，按版本处理旧任务。使用旧快照验证恢复，避免运行中的工作仍指向被移除的节点。
:::

## 故意让“业务成功”和“节点成功”相差一步

PyCharm 打开 `tests/test_agent.py`，单独运行 test_crash_after_commit。它给图注入一个写入器。先调用真正的 SQLite 写入，等事务提交，再抛出 RuntimeError。后面的检查在重新打开的连接上进行。

```python [测试片段 · 在已有测试里打断点]
def fail(db, key):
    write_once(db, key)
    raise RuntimeError("after commit")
```

| 观察点 | 业务库 | 图进度 |
|---|---|---|
| 审批前 | 没有工单 | 等待输入 |
| 故障刚发生 | 已有一行 | ticket 尚未成功返回 |
| 新连接恢复 | 同一任务仍只有一行 | 状态变成 ticketed |

先查询外部是否已经成功，有回执就复用，确认未执行才重新发起。外部无法提供查询或幂等能力时，留在“结果未知”，交由人工对账。这个测试注入的是受控异常，无法覆盖断电和磁盘损坏。对照[长任务执行控制](../multi/harness)，再看一次只读查询在落盘前中止时怎样计费。

## 自己动手

在 PyCharm 中运行 `agent_labs/a19_recovery.py`。将第二阶段的决定换成 `reject`。再将第二阶段配置临时切到 `t2`，观察断言位置。

::: details 展开参考解法与验收结果
同线程会输出 resume rejected。新线程无法读到 t1 的等待点，断言失败。恢复原线程名后重新运行，注意每次右键运行都会建立全新的临时库。
:::

**状态持久化与可靠性** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts) · [故障处理](https://docs.langchain.com/oss/python/langgraph/fault-tolerance) · [持久化](https://docs.langchain.com/oss/python/langgraph/persistence)
