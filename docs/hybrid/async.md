# 异步 Agent 任务系统

客服按下“排查”，页面转了一圈，网络断开。她再次提交，系统应该继续先前的调查，还是新建一份报告？这一章沿着一次请求看 Java 与 Python 如何对“同一次”达成一致。

## 一次点击有三个编号

| 编号 | 谁生成 | 什么时候复用 |
|---|---|---|
| `Idempotency-Key` | 能识别点击意图的客户端 | 同一请求超时重放时沿用，主动重新调查时换新 |
| `task_id` | Python 第一次成功写库 | 看进度、订阅事件、取消和审批，都带这个号 |
| `trace_id` | 本次调用的追踪入口 | 用于排障，同一个任务的重试可以有新链路 |

下面是一笔实际格式的提交。例子里的 `minute` 是从教学时钟 10:00 起算的分钟数，便于复现临界值。真实系统应从可信的支付时间和服务端时钟计算。

```http
POST /tasks HTTP/1.1
Host: 127.0.0.1:8021
Content-Type: application/json
X-Demo-Key: demo-a
Idempotency-Key: investigate-a17-01

{"orders":["A17","T30"],"minute":20}
```

Java 转发至 8020。Python 校验订单列表、身份和请求键，以 `(owner, key)` 唯一约束保存请求体及追踪上下文。下面是首个响应的节选，任务号为示意值。

```json
{"task_id":"abcd1234abcd1234abcd1234abcd1234","status":"QUEUED","results":[],"receipts":[]}
```

HTTP 202 表示已受理。Java 在 Python 完成受理后就能释放这次请求占用的资源。一个 30 秒的调查不必占用 Java 往返的连接 30 秒。Java 也不应在等待整个调查期间持有订单行锁，否则 Worker 回查同一条订单时可能被锁挡住。

## 从报告看懂状态

```text [一次可能的观察序列]
QUEUED → RUNNING → WAITING_APPROVAL → APPROVING → SUCCEEDED
                  A17 需复核          Java 写工单    已取得回执
                  T30 无法确认
```

- `RUNNING` 可能已有部分结果。列表中当前只有 A17 不代表 T30 可以跳过。
- 调查结束且没有 `review` 时可以直接 `SUCCEEDED`，包括某单结论为 `unknown`。这时任务结束，订单事实仍不确定。
- `WAITING_APPROVAL` 允许人选择批准或取消。进入 `APPROVING` 以后，写操作可能已发生，取消返回 409。要补齐回执或进入人工对账。
- `FAILED` 是任务执行失败。`CANCELLED` 表示停止继续处理。两者都不能推导出支付失败。

## 同一份待审批报告，两个按钮谁先生效

[第 14 章](./java-client)的同键重试已经解决了“是不是同一个任务”。这里换一个问题。页面打开时，A17 正在等待人工审批，两个窗口分别点了取消和批准。就算两个窗口都读到了 `WAITING_APPROVAL`，最后也只能有一方先改变任务状态。

Java 真正开票前会向 Python 发 `reserve`。这个内部操作先把任务从待审批推进到 `APPROVING`，表示写入可能开始。下面用两份起点相同、编号不同的任务分别观察两种顺序。

| 时间 | 任务甲，取消先到 | 任务乙，预留先到 |
|---|---|---|
| 0 | WAITING_APPROVAL | WAITING_APPROVAL |
| 1 | cancel 得 200，状态变为 CANCELLED | reserve 得 200，状态变为 APPROVING |
| 2 | reserve 得 409，没有开票资格 | cancel 得 409，不能假定尚未开票 |
| 3 | GET 仍为 CANCELLED，回执为空 | GET 仍为 APPROVING，回执为空 |

唯一决定先后的是数据库条件更新。甲已经取消，收到 409 的审批者可以停止。乙的用户虽然没看到回执，却不能重新下一个决定。Java 可能恰好停在“工单已写入，确认还没发出”的位置，后续要[对照两端账本](./consistency)。

::: details 两种顺序各走一次，冲突后重新读取

`pending` 将一份已保存的 A17 结果设为待审批。`pytest.mark.parametrize` 让同一段测试以两套输入各执行一次，每次分配独立的临时任务库。测试控制的是请求先后顺序，无需靠线程碰巧同时执行。

<<< @/../examples/tests/test_hybrid.py#race [test_hybrid.py · 取消与预留]
:::

SSE 能及时展示变更，断线后用 GET 恢复最新快照。教学流遇到待审批、审批中或终态就结束，持续运行时最多观察约 4 秒。没有为每个中间状态保留独立事件。

::: details 同一键重发后返回的任务状态不同，算幂等失败吗？
检查任务号与业务副作用。Worker 可以在两次请求间推进任务。相同意图对应同一个任务，返回较新的快照是允许的。若同一用户和同一键提交另一份请求体，409 能及时暴露客户端错误。
:::

::: details 如果用户第二次点击时还没拿到任务号呢？
在第一次发包前保存意图和键。尚未拿到任务号就用原键重提相同请求体。客户端若每次点击都新建键，服务端无法仅靠任务去重解决重复点击，还要定义业务层的唯一范围。
:::

## 跨账号查询放在哪里检查

Alice 受理后，Bob 就算拿着相同任务号，通过 Java 请求 GET 也会得到 404。查询和订阅都要重新核对身份。直到用户有权读这份报告，页面才应展示下一步可选操作。

**Java 调用 Python AI 服务** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [HTTP 202 语义](https://www.rfc-editor.org/rfc/rfc9110.html#name-202-accepted) · [FastAPI 的 SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/) · [第九篇的任务存储](../production/queue)
