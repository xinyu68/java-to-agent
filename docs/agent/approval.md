# Human-in-the-loop 人工介入

10:20 仍未查到发放，规则允许登记异常。客服希望先看到证据，确认后才建工单。不能让一个 Web 请求一直占着线程等人点击，也不应让模型替人同意。

## 把审批拆成两次请求

1. 首次执行到 `interrupt(payload)`，图保存可恢复的等待状态，调用方拿到待展示的内容。
2. 前端展示订单、规则和计划执行的具体动作。程序释放本次请求。
3. 复核人作出决定。后端验证身份、任务归属和待办版本，再在原线程提交 `Command(resume=...)`。
4. 当前节点从头执行。到达同一个 interrupt 时，表达式获得恢复值，继续完成后续代码。

`agent_labs/a18_approval.py` 先模拟了一次拒绝。下面是它的审批函数。`interrupt` 第一次会暂停，恢复后才将人的选择交给 `answer`。`reenter()` 是这段示例的入口。

<<< @/../examples/agent_labs/a18_approval.py#review [agent_labs/a18_approval.py · 第一次拒绝]

```text
进入复核节点
{'order': 'A17', 'question': '允许建单吗'}
进入复核节点
拒绝
```

两次打印来自同一个节点。首次调用在等待点暂停，第二次重走中断前的代码。因此不能在打印的位置直接发通知、扣库存或创建工单。把不可逆动作移到审批通过后的独立节点，再加幂等约束。

第一次执行 `answer = interrupt(...)` 时节点暂停，还没有 `answer`。此时 `graph.get_state(cfg).interrupts[0].value` 是上面打印的订单号和复核问题。第二次进入同一节点，`interrupt` 才返回 `"reject"`，函数继续执行并给出“拒绝”。

类比 Spring 服务，首次请求保存待办，第二次请求根据任务号处理这条待办。等待期间不应该一直占用一个线程或开启数据库事务。LangGraph 在这里会重放节点开头的代码，局部变量也要重新建立。

## 容易写错的地方

- 不要把 interrupt 包在会吞掉中断信号的宽泛异常捕获中。
- 不在恢复前随意调整同一节点里多次中断的顺序。
- `"reject"` 也是非空字符串。用 `if answer` 会把拒绝当成真，必须比较明确枚举。
- 本例内存保存器只用来观察重入。跨进程恢复需要下一章的磁盘检查点。

实战接口只接收 approve 或 reject。调用者只能提交决定，不能带入一份替换过的业务状态。

::: details 换成新的 thread_id 再传 approve 能恢复原任务吗？
不能，新线程找不到原来的待审批检查点。应用层应拒绝不存在或不属于当前身份的任务。
:::

::: details 审批要等三天，如何处理证据变化？
保存待审批动作的版本、证据时间与范围。执行前再查订单和授权。关键事实改变时废弃旧决定，按需发起新的复核。下一个实验只改变发放事实。
:::

## 审批屏幕停留了二十分钟，条件还成立吗

10:20 触发复核。10:25 发放系统已经补发。10:40 审批人点击同意。这个人确实有权限，旧的发放证据却已经失效。服务要区分“当时看到的证据”和“现在仍允许的动作”。

1. 发起复核时保存动作类型、目标、关键事实版本、有效期和复核编号。向界面展示可理解的摘要。
2. 恢复时从可信身份校验当前审批人。若同一线程存在多处中断，使用具体中断编号关联决定，不能凭页面先后顺序配对。
3. 对重要动作重新读取发放状态。已补发时作废旧提议，向审批人展示变化。仍符合条件才执行带幂等键的写入。

## 把 10:25 的补发变成可重现的测试

`simulate(latest)` 使用与服务相同的图。它在本地替换发放查询，用 Mock 统计写入调用次数。`delivery` 是外层函数中的变量，内部读取器每次调用时才取它的当前值。第一次返回 empty，挂起后只改这个变量，保存在检查点里的旧证据仍是 empty。

<<< @/../examples/agent_labs/a18_approval.py#recheck [agent_labs/a18_approval.py · 模拟等待期间的变化]

最容易犯的错误是在批准后再次读取 `s["facts"]["query_delivery"]`。那是先前保存的空记录，对三组输入都会给出相同结论。

### 一次批准后还要经过哪两道检查

先把人工决定映射为明确状态，只有 approved 才走 recheck。再发起一次新的发放读取，只有仍然查空才进入 ticket。拒绝和取消都直接结束。

<<< @/../examples/agent/flow.py#approval [agent/flow.py · 从中断到写入]

`request_delivery` 复制输入并去掉旧值，避免读取器遗漏字段时把旧证据当成新证据。`recheck` 依次调用 `request_delivery → reader → check_delivery`。reader 就是初查时的读取器，切到异步 MCP 时也会复用它。这里的 `"timeout"` 是约定的状态值，真正抛出的读取异常需要走[故障恢复](./recovery)。

```text [a18_approval.py 后三行]
['empty', 'sent'] stale 写入调用 0 发放证据已变化或无法确认，旧审批失效，未建单。
['empty', 'empty'] ticketed 写入调用 1 审批通过，已建立模拟工单。
['empty', 'timeout'] stale 写入调用 0 发放证据已变化或无法确认，旧审批失效，未建单。
```

### 一个审批，为什么有三种结果？

| 恢复前的证据 | 恢复时收到 | 发放系统重新返回 | 最终状态 | 建单调用 |
|---|---|---|---|---:|
| 10:20 查空 | 同意 | sent，期间已经补发 | stale，原审批不再适用 | 0 |
| 10:20 查空 | 同意 | empty，仍没有记录 | ticketed | 1 |
| 10:20 查空 | 同意 | timeout，暂时核实不了 | stale，需要重新确认 | 0 |

三行的检查点里都是同一份旧事实。真正影响结果的是 `check_delivery` 收到的新值。第一行已经补发，第三行暂时查不到，两行都不应创建工单，面向用户的原因却不同。

::: details 可选 · 配套工程中只看三次重查和写入次数

```python
from agent_labs.a18_approval import simulate

for value in ("sent", "empty", "timeout"):
    print(simulate(value))
```

```text
(['empty', 'sent'], 'stale', 0)
(['empty', 'empty'], 'ticketed', 1)
(['empty', 'timeout'], 'stale', 0)
```

列表中左边是挂起前的结果，右边是批准后重查的结果。最后一列统计模拟写入器的调用次数。真正的 SQLite 落库与重复提交见[幂等性](./idempotency)。
:::

这仍有时间窗口。重新读取与正式写入之间可能又发生变化，重启后也可能直接从 ticket 节点恢复。真实系统要在写入侧比较业务版本或执行条件更新，配合幂等回执。课堂只演示单个动态中断、任务归属、发放重查和写入防重。

::: details 为什么示例中的“进入复核节点”会打印两次？
恢复时节点从开头执行。把邮件通知直接放在 interrupt 前就可能重复发送。用单独节点和可去重的业务事件表示通知，复核节点只负责等待输入与解释决定。参见 [LangGraph 中断](https://docs.langchain.com/oss/python/langgraph/interrupts)。
:::

## 两次复核时，两笔订单恰好都符合条件

只检查“还没发放”无法发现用户已经换单。`try_order_switch.py` 先用 `current(path)` 读出本会话最新的任务和订单，再用 `config(task)` 找到对应线程。没有中断时直接返回已知状态。`Command(resume=decision)` 把这次回答送进选中的中断点。

<<< @/../examples/try_order_switch.py#resume [try_order_switch.py · 提交前核对任务]

先后申请 A17 和 A18，随后批准第一份时，函数第一行就会返回 `expired`。批准第二份才会进入图。若对第二份先明确拒绝，结果为 `rejected`，随后再按批准仍读到原来的拒绝结果。想重新申请应建立新任务。

还有一个时间窗口。检查当前任务时用户尚未改口，写入前却已经换单。[下一页](./recovery)把最后一次核对放到业务写入事务里。

## 如果复核人点了拒绝

只有精确匹配 `approve` 的决定才能通过本页第一个示例。“false”即使是非空字符串，也不能作为同意的依据。完整流程收到 `reject` 后直接结束，状态为 `rejected`，只有挂起前的一次发放查询，没有第二次读取，也不会创建工单。

**状态持久化与可靠性** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts) · [持久化](https://docs.langchain.com/oss/python/langgraph/persistence)
