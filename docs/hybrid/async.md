# 异步 Agent 任务系统

客服按下“排查”，页面转了一圈，网络断开。她再次提交，系统应该继续先前的调查，还是新建一份报告？这一章沿着一次请求看 Java 与 Python 如何对“同一次”达成一致。

## 一次点击有三个编号

| 编号 | 谁生成 | 什么时候复用 |
|---|---|---|
| `Idempotency-Key` | 能识别点击意图的客户端 | 同一请求超时重放时沿用，主动重新调查时换新 |
| `task_id` | Python 第一次成功写库 | 看进度、订阅事件、取消和审批，都带这个号 |
| `trace_id` | 本次调用的追踪入口 | 用于排障，同一个任务的重试可以有新链路 |

试读下面的报文。例子里的 `minute` 是从教学时钟 10:00 起算的分钟数，便于复现临界值。真实系统应从可信的支付时间和服务端时钟计算。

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

## 在 PyCharm 里发两遍

按[环境说明](../reference#hybrid)运行 Java 业务服务和 `main_hybrid.py`。在工程根目录新建练习脚本。一次运行生成一个新意图，三次请求共用一个键。

```python [repeat_submit.py]
from uuid import uuid4
import httpx

headers = {"X-Demo-Key": "demo-a", "Idempotency-Key": uuid4().hex}
with httpx.Client(base_url="http://127.0.0.1:8021", headers=headers,
                  timeout=8, trust_env=False) as api:
    def send(minute):
        return api.post("/tasks", json={"orders": ["A17", "T30"], "minute": minute})

    first, repeat, changed = send(20), send(20), send(5)
    print(first.status_code, repeat.status_code, changed.status_code)
    uid = first.json()["task_id"]
    print(uid == repeat.json()["task_id"])
    print(api.get(f"/tasks/{uid}").json()["status"])
```

```text [前两行固定，第三行为一次示例]
202 202 409
True
RUNNING
```

如果第三行已经是待审批，表明 Worker 在你查询前完成了。SSE 用于尽快展示变更，断线后用 GET 恢复当前快照。教学流遇到待审批、审批中、终态就结束，持续运行中的连接最多取约 4 秒的快照。这个接口没有持久化每个事件，也没有承诺重放所有中间状态。

::: details 自测 · 同一键重发后返回的任务状态不同，算幂等失败吗？
检查任务号与业务副作用。Worker 可以在两次请求间推进任务。相同意图对应同一个任务，返回较新的快照是允许的。若同一用户和同一键提交另一份请求体，409 能及时暴露客户端错误。
:::

::: details 面试追问 · 如果用户第二次点击时还没拿到任务号呢？
在第一次发包前保存意图和键。尚未拿到任务号就用原键重提相同请求体。客户端若每次点击都新建键，服务端无法仅靠任务去重解决重复点击，还要定义业务层的唯一范围。
:::

## 自己动手

把第三个调用替换成 GET 查询，再把身份切成 `demo-b`。从 Java 入口检查能否看见前一位用户的结果。回到原身份，取消任务并申请审批。

::: details 参考解法与验收
在上面 `with` 块内追加以下代码。该批次包含 A17 的 20 分钟样本，未审批前可以取消。

```python
    path = f"/tasks/{uid}"
    print(api.get(path, headers={"X-Demo-Key": "demo-b"}).status_code)
    print(api.post(path + "/cancel").json()["status"])
    print(api.post(path + "/approve").status_code)
```

预期依次为 `404`、`CANCELLED`、`409`。若第一次就收到 422，检查请求键字符和 `minute` 是否为整数。若返回 502，先看 Python 是否监听 8020。
:::

**Java 调用 Python AI 服务** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [HTTP 202 语义](https://www.rfc-editor.org/rfc/rfc9110.html#name-202-accepted) · [FastAPI 的 SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/) · [第九篇的任务存储](../production/queue)
