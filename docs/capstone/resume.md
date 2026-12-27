# 实现人工复核与任务恢复

调查 REC-018 时，账户侧记录 10 000 分，业务侧记录 9 000 分。程序标记 `amount`，需要人工核实 1 000 分差额。值班同事输入“已核对，保留异常”，点了提交，页面还没收到确认就断开了。再次点击时，怎样证明第一次提交有没有生效？

本章把三个时刻分开观察。先让图在人工节点停下，再从新的进程恢复，最后重放一次相同的提交。全过程只写本机教学记录，不执行资金操作。

## 等待意味着释放执行资源

调查图中的人工节点很短。

<<< @/../examples/reconcile/agent.py#pause

第一次走到 `interrupt`，LangGraph 保存足以恢复的状态，并把中断信息交给调用者。此时 `note` 还没有值。调用结束后，连接可以关闭，程序可以退出，完全无需让一个 Python 线程守着审批页面。

恢复时，使用相同的 `thread_id` 和 `Command(resume=...)`。节点会从头重新执行，原先的 `interrupt` 这次返回人工意见。因此不要在中断点之前发送一次性通知或创建外部工单。若确实存在此类副作用，应把它隔离到单独步骤，按业务唯一键做幂等。

## 任务表和检查点各解决什么问题

| 本地文件 | 保存的内容 | 谁依赖它 |
|---|---|---|
| `exercise.db` 中的 `rec_tasks` | 任务号、租户和页面可读的调查结果 | 列表、详情、重复提交检查 |
| `exercise.db.graph.sqlite3` | 图的线程与节点状态 | 恢复等待中的流程 |

两个文件放在同一个可写目录。仅拷走任务表仍然能看到“待复核”，但无法找到正确的等待位置。部署时要将整个数据目录持久化，并在停止写入后做一致性备份。这里没有跨两个 SQLite 文件的分布式事务。

配套测试 `test_missing_checkpoint_must_not_complete` 在临时目录把检查点移到备用文件，恢复请求被拒绝，原任务仍在等待。排查这类问题时，先检查目录挂载与文件是否配套，再考虑重放意见。

调查任务以随机 `task_id` 标识，每次新排查获得新的编号。恢复请求使用原编号。网页端把“重新调查”和“提交复核”做成两个动作，正是因为它们的业务语义不同。

<ReconcileLab kind="resume" />

## 两个进程共享的只有磁盘记录

下面两份脚本通过同一个演示目录交接。第一份产生任务，把随机编号放进 `task.txt`。第二份只拿到这个编号和磁盘上的两份数据库，不依赖第一份脚本在内存中保留的对象。

```python [pause_case.py]
from pathlib import Path

from reconcile import agent, ledger

folder = Path(__file__).resolve().parent / "data" / "review-exercise"
folder.mkdir(parents=True, exist_ok=True)
db = folder / "exercise.db"
ledger.seed(db)
case = agent.investigate(db, "REC-018")
(folder / "task.txt").write_text(case["task_id"], encoding="utf-8")
print(case["status"], case["state"], case["facts"]["diff_cents"])
```

```text [第一个进程结束前]
amount WAITING_REVIEW 1000
```

第二份脚本只恢复旧任务。再次运行第一份会新建调查，`task.txt` 也会指向另一个编号。

```python [resume_case.py]
from pathlib import Path

from reconcile import agent

folder = Path(__file__).resolve().parent / "data" / "review-exercise"
db = folder / "exercise.db"
task_id = (folder / "task.txt").read_text(encoding="utf-8")
case = agent.resume(db, task_id, "已核对，保留异常")
print(case["status"], case["state"], case["note"])
print(case["trace"].count("REVIEWED"))
```

```text [连续运行第二个脚本两次，每次都看到]
amount REVIEWED 已核对，保留异常
1
```

`amount` 仍在，因为原始差额没有改变。`REVIEWED` 只说明已经留下意见。不同意见再次提交会被拒绝，`agent.detail(db, task_id)` 读到的仍是首次意见。

## 两个请求同时进来怎么办

先读真实恢复函数，注意数据库的写入事务包住了哪些操作。

<<< @/../examples/reconcile/agent.py#resume

1. 去掉首尾空白，限制意见长度。空内容不能通过。
2. [SQLite 的 `BEGIN IMMEDIATE`](https://www.sqlite.org/lang_transaction.html) 先申请本机任务库的写入权，再按租户和任务号读取任务。第二个并发恢复要等锁释放，也可能等到超时。这样可以防止两个请求同时读到旧状态后各自覆盖。
3. 已完成且内容相同，返回原结果。状态不同或意见冲突，拒绝覆盖。
4. 打开另一个检查点文件，确认图在 `review` 等待后才注入意见。如果图已走完但任务表仍停在旧状态，读取图中已保存的意见，与本次内容匹配后再修复任务表。
5. 用同一个任务号更新原记录，追加一次 `REVIEWED` 事件，离开事务块后提交。

这个办法适合单机课堂服务。恢复节点只处理本地意见，锁内没有模型推理和远程 HTTP 调用。若引入远程工单，长时间占用 SQLite 写锁会影响其他任务。应缩短事务，持久化待执行意图，通过外部幂等键和可查询回执对账。

## 故障发生在哪两个提交之间

```text [模拟断开]
任务表  WAITING_REVIEW ────────── 未更新 ───────→ 重试时补齐
图线程  停在 review ── 收到意见并走到 END ─────→ 读取原意见
```

`tests/test_reconcile_agent.py` 的 `test_recover_after_checkpoint_before_projection` 专门模拟这个窗口。它直接推进图，故意不更新页面读取的任务表，然后重放同一意见。若两个持久化文件都损坏，或者任务调查尚未生成可见记录，本例没有承诺自动修复。恢复逻辑只覆盖已存在的待复核任务。

::: details 只用订单号作为幂等键会有什么问题？
同一订单在 10:05 与 10:20 可以有两次合理的独立调查。按订单号去重会把第二次调查当成重复请求。这里把一次调查的 `task_id` 作为一次意见写入的边界，同一任务的重放才应该返回已有结果。
:::

## 甲乙同时提交，谁说了算

假定甲先拿到写锁。等乙拿到锁时，它会重新读取任务，看到的已经是 `REVIEWED`，因此无法写入“乙”。如果乙先拿到锁，下表中的名字就会互换。

| 时刻 | 提交 | 观察到的结果 | 已保存的意见 | REVIEWED 次数 |
|---|---|---|---|---:|
| 两个线程同时出发 | 甲、乙 | 只接受一份，另一份收到状态错误 | 甲 | 1 |
| 新进程读到原任务号 | 甲 | 返回老记录 | 甲 | 1 |
| 再看差额 | 无 | `amount` 仍差 1 000 分 | 甲 | 1 |

`Barrier(2)` 让两个线程都就绪后再发起请求。断言接受两种赢家，却不接受“两份都成功”或“两份都丢失”。子进程拿到实际胜出的内容再次提交，所以无须猜测线程调度顺序。

::: details 并发提交和新进程重放的完整测试

<<< @/../examples/tests/test_reconcile_agent.py#race

:::

::: details 若第一次恢复就在另一个进程中进行

<<< @/../examples/tests/test_reconcile_agent.py#recovery

这里父进程留下待复核任务，子进程首次提交，父进程再读到同一个结果。改变租户会得到 `LookupError`，知道编号也不能代替其他租户复核。
:::

延伸阅读 · [LangGraph 的中断与恢复语义](https://docs.langchain.com/oss/python/langgraph/interrupts) · [下一章将业务读取切换到 Java](./java)

**构建能够自主调查的 Agent · 20 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
