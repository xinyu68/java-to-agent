# 实现 Java 业务服务与工单审批

> 客服批准了 A17 的复核。Java 已经写入工单，但在把工单号送回 Python 前发生超时。此时页面显示 APPROVING。再点一次批准，会开第二张单吗？

这次把调查结论变成可核对的业务记录。练习使用两份独立持久化数据。Python 任务表保存任务、调查结果和确认后的回执，Java 的文件型 H2 保存已创建的工单。所有账户和订单都是教学样本，写入确实会发生在本机。

## 先把只读工具与写入口分开

| 请求 | 调用者 | Java 要检查什么 |
|---|---|---|
| `GET /order/A17` | 调查工具 | 当前用户是否拥有该订单 |
| `GET /payment/A17` | 调查工具 | 再次检查可见性，返回支付状态 |
| `GET /delivery/A17` | 调查工具或独立 MCP 服务 | 再次检查可见性，区分 sent、empty 和 timeout |
| `POST /tasks/{uid}/approve` | 人工审批入口 | 身份、任务归属、状态、候选单和已有回执 |

前面三个读接口已经在[首次联调](./first-call)中实现。可直接走 [Python 工具适配器](./adapter)，也可单独复现 [Java MCP Server](./mcp-server) 的只读工具。本次主流程由 Python 通过 HTTP 取订单事实。**模型工具列表里不提供批准或建单能力。**

对于下面的结果，Java 只接收任务编号，不让调用者在批准请求中指定 `orders`、`owner` 或 `receipts`。它从 Python 重新获取可信任务快照。示例省略了每单具体的事实字段。

```json
{
  "task_id": "0123456789abcdef0123456789abcdef",
  "status": "WAITING_APPROVAL",
  "results": [
    {"order":"A17","status":"review"},
    {"order":"T30","status":"unknown"},
    {"order":"P40","status":"presale"}
  ],
  "receipts": []
}
```

A17 符合复核条件。T30 缺乏发放证据，P40 适用预售条款，均不能直接写工单。Java 对候选订单再检查归属、普通商品、已付款、发放查空。当前代码把时间和条款适用性的判断留给已存储的调查结果；真实系统还需核对当前业务版本和审批人的权限。

## 按顺序走完三个步骤

```text
用户             Java 业务服务               Python 任务服务
 │批准 uid           │                             │
 ├─────────────────►│ POST /tasks/{uid}/reserve   │
 │                  ├────────────────────────────►│ 条件更新
 │                  │◄────────────────────────────┤ APPROVING
 │                  │ 写入 H2，取得真实工单号       │
 │                  │ POST /tasks/{uid}/approve   │
 │                  ├────────────────────────────►│ 校验并保存 receipts
 │◄─────────────────┤◄────────────────────────────┤ SUCCEEDED
```

### 第一步，先取得审批权

如果先用 GET 查到 WAITING_APPROVAL，几毫秒后写工单，这段时间用户仍可能取消。Python 的 `/reserve` 通过条件更新争取一次状态转换。取消先成功，审批得到 409，Java 不写。审批先成功，任务进入 APPROVING，取消得到 409。

同一批准意图遇到 APPROVING 时可以继续恢复流程，意味着两个并发请求都有可能走到写入步骤。这个状态转换解决了取消和批准之间的冲突，**还需要数据库解决重复写**。

### 第二步，为每一笔可执行动作设计唯一键

```sql
CREATE TABLE IF NOT EXISTS tickets (
    owner_id VARCHAR(16),
    task_id CHAR(32),
    order_id CHAR(3),
    ticket_id VARCHAR(40) NOT NULL,
    PRIMARY KEY (owner_id, task_id, order_id)
)
```

只用 `task_id` 会挡住同一批次中的第二笔合法订单。只用 `order_id` 又会挡住未来独立发起的复核。这里选择“同一用户、同一调查、同一订单最多一张工单”。如果产品要求同一订单不能同时有两张未关闭的工单，就要按订单和活跃状态另设约束。

<<< @/../examples/hybrid/business/src/main/java/lab/business/Tickets.java [Tickets.java]

先生成候选号，再尝试插入。数据库接受第一次写入。若另一个请求已提交同一主键，Spring 将数据库异常转换为 `DuplicateKeyException`，用同一组三个字段读回原来的号码。只有这个确定的唯一冲突走重读路径，磁盘故障、连接中断等错误仍须暴露并排查。

这里每个 SQL 在默认自动提交模式执行，没有包住整条审批链路的 Java 事务。不要给当前实现直接套大事务后照搬到其他数据库。部分数据库在事务内出现约束异常后，须回滚或回到保存点才能继续查询。跨进程网络请求也不应长期占用数据库事务。

### 第三步，回传已提交的工单号

Java 依据 `results` 的原有顺序筛选 `review`，先校验完所有候选，再逐笔写入。最后提交 `{"receipts":["T-…"]}`，这里省略随机 UUID。Python 检查状态、数量和重复号，更新任务后才返回 SUCCEEDED。重放已经成功的审批时，Java 还会按候选订单对照票号，账本一致才返回持久化的回执。

::: details 展开 Java 入口，对照预留、写票和确认
先看 `python.call(... "/reserve" ...)`，再看 `tickets.issue`，最后看构建 `receipts` 后的确认调用。向 Java 发送的故障头不会转发给 Python。

<<< @/../examples/hybrid/business/src/main/java/lab/business/TaskController.java [TaskController.java]
:::

::: details 展开 Python 的条件更新与重放检查
两个服务之间的固定 `X-Lab-Caller` 是本机演示标记，任何知道标记的人都可能仿造。真实环境需要限制内部端点可达性、验证服务身份、绑定审批人和获批内容，并对工单号与业务意图做核对。

<<< @/../examples/hybrid/approval.py [hybrid/approval.py]
:::

## 同样是第二笔出错，为什么有时一张票都没有

先把 `TaskController.approve` 里的两个循环分开。第一圈只收集候选，检查当前身份、订单资格和重复编号。第二圈才调用 `tickets.issue`。两个循环之间就是“全批通过检查”和“开始逐笔写入”的分界。

| 预留响应给出的候选 | 发生故障的位置 | 第一次调用结束后 H2 中的工单 |
|---|---|---|
| A17 review、P40 review | P40 是预售，预检返回 409 | 0 |
| A17 review、A17 review | 第二次出现 A17，预检返回 409 | 0 |
| A17 review、A18 review | 两笔都合格，第二次 issue 前注入中断 | 1，只有 A17 |
| 同一任务重放 A17、A18 | A17 复用原号，A18 首次写入 | 2，按两笔的顺序确认一次 |

A18 是和 A17 同属 Alice 的普通订单，已支付，发放查空。第三行的故障只在 `BusinessTest.recoverBetweenTwoOrders` 中注入。它让第二次写入先失败一次，保留已提交的 A17。第二轮对 A17 仍会走到 `issue`，但数据库主键使它只能拿回原票号。

::: details 预检、部分写入、票号冲突的 Java 测试

`validateAllBeforeFirstWrite` 核对前两行，`recoverBetweenTwoOrders` 对比重放前后的第一张票。`ledgerWinsOverConflictingProof` 检查[第 22 章](./consistency)的 T-7 与 T-8 冲突。测试用内存 H2 和本机 HTTP 替身，调用次数来自确认端点。

<<< @/../examples/hybrid/business/src/test/java/lab/business/BusinessTest.java [BusinessTest.java]
:::

## 另一处中断，票都写完了，Python 还没确认

下面脚本主动创建一份新调查。A17 需要复核，T30 和 P40 不开票。课堂开关 `X-Demo-Lose-Reply` 让 Java 在完成整批写入后返回 504。这条路径与上面“两笔之间停住”的注入位置不同。

::: details 可选复现 · 两端服务已启动时的完整请求

```python [recover_approval.py]
from time import sleep
from uuid import uuid4

import httpx

with httpx.Client(base_url="http://127.0.0.1:8021", timeout=8, trust_env=False,
                  headers={"X-Demo-Key": "demo-a"}) as client:
    created = client.post("/tasks", headers={"Idempotency-Key": uuid4().hex},
                          json={"orders": ["A17", "T30", "P40"], "minute": 20})
    created.raise_for_status()
    path = "/tasks/" + created.json()["task_id"]
    for _ in range(100):
        snapshot = client.get(path)
        snapshot.raise_for_status()
        if snapshot.json()["status"] == "WAITING_APPROVAL":
            break
        sleep(0.1)
    else:
        raise RuntimeError("尚未取得待审批快照，请先检查调查状态")

    approve = path + "/approve"
    lost = client.post(approve, headers={"X-Demo-Lose-Reply": "1"})
    print(lost.status_code, client.get(path).json()["status"])
    print("取消", client.post(path + "/cancel").status_code)
    confirmed = client.post(approve)
    confirmed.raise_for_status()
    receipts = confirmed.json()["receipts"]
    repeated = client.post(approve)
    repeated.raise_for_status()
    print(confirmed.json()["status"], len(receipts), repeated.json()["receipts"] == receipts)
```

:::

这次真实本机 HTTP 验证得到三行输出。
```text
504 APPROVING
取消 409
SUCCEEDED 1 True
```

第一行是 Java 在数据库写入之后、通知 Python 之前主动返回的模拟故障。此时页面还没收到工单号。第二行说明这一阶段已无法撤销审批。最后一行证明同一任务反复请求拿到同一份回执。

最后一个 `True` 只说明两次收到相同的回执。`approvalReusesCommittedTicket` 另外直接查询了内存 H2。模拟 504 后已经有票，去掉故障头重试，确认接口收到的仍是原号，表里始终只有一行。

## 如果重试也没有恢复

| 看到什么 | 先检查什么 | 恢复动作 |
|---|---|---|
| 第一次批准返回 409 | 是否仍在调查、已取消或根本没有待复核订单 | 重新查询任务，不强改状态 |
| 每次都是 504 | 是否一直携带故障头，或者上游读超时 | 去掉故障头，沿用原任务编号 |
| APPROVING 长期不动 | 工单表是否已有部分记录，确认接口是否可达 | 按原键对账，补齐缺失动作 |
| 重启后出现不同工单号 | IDEA 工作目录或数据源是否变化 | 检查实际连接的 H2 文件，暂停继续写入 |

示例默认使用相对工作目录下的 `data/hybrid-tickets.mv.db`。两次运行需要指向同一份数据库。此处由调用者主动重试，未实现定时修复器。实际部署应监测长期处于 APPROVING 的任务，提供受控补偿与人工处理渠道。

::: details 如果写完两笔工单中的第一笔就宕机呢？
第一笔已独立提交，重试会按主键取回原号。第二笔没有记录，可以首次创建。收齐号码后按约定顺序确认。若业务要求两笔工单必须同时生效，当前逐笔提交策略不满足要求，需要重新设计本地事务和跨系统补偿。
:::

::: details 能承诺整条链路只执行一次吗？
可以承诺的是，在这份持久库及给定主键范围内，最多写入一条工单记录。网络请求、查询和插入尝试都可能重复。若工单创建后还要发送短信或调用第三方，外部效果需要独立的幂等键、投递记录和对账机制。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [Spring JDBC 的 JdbcTemplate](https://docs.spring.io/spring-framework/docs/5.3.31/javadoc-api/org/springframework/jdbc/core/JdbcTemplate.html) · [唯一键冲突异常](https://docs.spring.io/spring-framework/docs/5.3.31/javadoc-api/org/springframework/dao/DuplicateKeyException.html) · [综合联调](./workshop)
