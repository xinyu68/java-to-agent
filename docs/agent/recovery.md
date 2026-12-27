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

## 两个进程如何接上同一笔调查？

`sys.executable` 沿用当前 PyCharm 解释器。脚本从自身位置定位工程，不需要手动切换目录。

<<< @/../examples/agent_labs/a19_recovery.py [agent_labs/a19_recovery.py]

```text
start review
resume ticketed
```

第一次停在 review。父进程等它退出再启动第二次。第二次先断言 `interrupts` 非空，随后同意建单。如果第一阶段的观察时间是 10:05，任务会直接得到 wait，第二次没有审批可处理，这正是断言的意义。

## 节点报错时怎样续跑

若工单已经写入，但 ticket 节点在返回前抛错，先核实业务写入和待执行节点。此时审批已经完成，不要再提交批准。对应的测试 `test_crash_after_commit` 重建图，检查 `next == ("ticket",)`，然后调用 `app.invoke(None, cfg)` 继续待执行工作。重放仍有可能再次尝试插入，去重见[下一章](./idempotency)。

对于暂时性网络错误可以设置有限次数的 RetryPolicy。非法参数、业务拒绝不适合原样重试。下面的实验用已验证的任务结果模拟重启过程。

<AgentLab mode="recovery" />

::: details 只把第一阶段的 Python 字典传给第二阶段，够不够？
它可能只有业务数据，没有挂起位置、执行版本和待处理任务。恢复要依赖兼容的图与持久化检查点。
:::

::: details 代码发布改了节点名，旧任务怎么办？
保留旧节点或路由兼容层，按版本处理旧任务。使用旧快照验证恢复，避免运行中的工作仍指向被移除的节点。
:::

## 故意让“业务成功”和“节点成功”相差一步

`tests/test_agent.py` 里的 `test_crash_after_commit` 给图注入一个写入器。先调用真正的 SQLite 写入，等事务提交，再抛出 RuntimeError。后面的检查在重新打开的连接上进行。

```python [故障注入片段 · 模拟事务提交后报错]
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

## 恢复时，决定和任务号分别影响什么？

同一个 t1 传入拒绝，等待点仍能找到，新的决定会让任务进入 `rejected`。若第二个进程拿着 t2，它在当前库中没有对应中断，恢复前的检查就会失败。线程号用来找回哪一份任务，决定用来回答那份任务正在等待的问题。

## 两个进程，旧审批和新审批先后到达

同一个人先查 A17 再改成 A18，两笔都在 10:20 到达审批点。第一个进程退出。第二个进程拿到临时数据库的位置，先恢复旧任务，再连续两次提交当前任务的批准。

```text
session7-v1 A17 review
session7-v2 A18 review
expired []
ticketed [('session7-v2', 'A18')]
ticketed [('session7-v2', 'A18')]
```

方括号里是从业务结果表重新查到的全部记录。第三行找得到旧快照，却没有写入。第五行重复提交，仍只有一份 A18 回执。单看两个 `ticketed` 字符串，无法证明实际只写了一行。

### 为什么恢复前核对过一次，写入前还要核对

调查图调用写入器前，已经把任务与原始订单存进 `ticket_targets`。下面的写入器在一个 SQLite 写事务里读当前目标和原绑定，只有两者都能对上才写 `accepted`。`BEGIN IMMEDIATE` 先取得写事务，防止这段检查与插入之间又有另一个写事务切换目标。`ON CONFLICT(task) DO NOTHING` 依靠任务主键去重。

<<< @/../examples/try_order_switch.py#persist [try_order_switch.py · 写入端的最后一关]

将改口插到“恢复前检查通过”和“执行写入”之间，结果会变为 `写入时目标已变`，表仍为空。这里抛出异常，外层应把原因展示给复核人，不能显示已开单。这个独立实验限定一个课堂会话、一位已认证用户，写入与目标表在同一数据库中。分属两个服务时，需要由实际写入方持有版本校验和幂等约束，见[跨服务一致性](../hybrid/consistency)。

::: details 可选 · 完整的两进程示例
在 PyCharm 运行 `try_order_switch.py`。第一段进程把两个等待点写入同一个 SQLite 文件，第二段进程重新打开数据库。关联实验使用同一目录的 `agent.flow`，不需要模型账号。

<<< @/../examples/try_order_switch.py [try_order_switch.py]
:::

**状态持久化与可靠性** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts) · [故障处理](https://docs.langchain.com/oss/python/langgraph/fault-tolerance) · [持久化](https://docs.langchain.com/oss/python/langgraph/persistence)
