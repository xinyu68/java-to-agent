# 混合 AI 应用架构设计

进入综合实战。假设客服在 10:20 提交了四个订单号，A17、T30、P40、A17。最后一个重复了。系统要交付三条调查结论，其中只有一条可以在人工审批后创建工单。

先写清楚预期结果，后面三章再逐项验证。这样联调出错时，你可以先判断是哪一条约定没有满足。

## 准备一份贯穿三端的输入

```json
{"orders":["A17","T30","P40","A17"],"minute":20}
```

课堂身份为 `demo-a`，幂等键每次新调查生成一次。对这次调查重放请求时，身份、键和请求体都保持原样。**同一请求内的重复订单、重复发送的请求、重复审批是三个不同的问题。**

| 订单 | Java 提供的有效事实 | Python 侧判断依据 | 预期建议 | 允许进入工单清单 |
|---|---|---|---|---|
| A17 | 普通、已支付、发放查空 | A1，20 分钟超过 15 分钟 | `review` | 是 |
| T30 | 普通、已支付、查询超时 | 发放证据不确定 | `unknown` | 否 |
| P40 | 预售、已支付、发放查空 | A2，应核对预售约定 | `presale` | 否 |

第二个 A17 不会生成新的调查结果。整批任务到了 `WAITING_APPROVAL`，也不能把整批订单都交给写接口。审批范围只包含 `review` 对应的 A17。

## 先画两条独立的调用路径

```text
路径一 · 受理与调查
客户端 → Java 8021 → Python 8020 → 任务表
客户端 ← 202 + task_id ← Java ← Python

Python Worker → LangGraph → Java 8021 的订单、支付、发放读取接口
                          → Python 本地 MCP 的规则检索工具
Python Worker → 任务表，逐单保存结果

路径二 · 人工审批
客户端 → Java 8021 → Python 8020 占用审批状态
             Java → H2，写入或读取已有工单
             Java → Python 8020，确认票号
客户端 ← Java 返回带回执的任务快照
```

这里有一个容易忽略的问题。Java 调 Python，Python 又回调 Java，会不会循环？先看接口和调用时机。

1. Java 的 `POST /tasks` 只等待任务受理，Python 将任务写入数据库就可以回应。
2. Python Worker 随后通过独立的 `GET /order/{id}`、`GET /payment/{id}` 和 `GET /delivery/{id}` 读取事实。这些只读方法不会再次提交调查。
3. 审批由用户发起，工具没有写工单入口。Java 写入时不会要求 Python 重新调查一遍。

若 Java 持有数据库行锁并同步等完整调查，Python 又需要读取相同行，就可能阻塞到超时。即使没有行锁，也要留意等待中的长连接是否耗尽处理回调的线程和连接。这里用短时受理、异步执行以及独立的读取接口减少依赖。

::: tip Java MCP Server 放在哪里
主线使用 Java HTTP 接口承载三种事实读取，规则检索仍由 Python 本地 MCP 工具完成。第 18、19 章的 JDK 21 服务在 `8022` 演示另一种工具接入方式。它使用固定课堂身份，不加入这里的双身份验收。只跑本章主线时，无需启动该服务。
:::

## 一份状态由谁负责

| 记录 | 写入方 | 用来回答的问题 |
|---|---|---|
| 订单归属、商品类型、支付与发放 | Java 侧合成样本 | 目前有哪些可见的业务事实 |
| 任务 ID、领取次数、已完成订单 | Python 任务库 | 任务是否受理，恢复时从哪里继续 |
| 可审批清单和审批进度 | Python 任务库 | 当前阶段能否占用审批或取消 |
| 工单号与业务唯一键 | Java H2 | 外部写入是否已经发生 |
| 已确认的票号列表 | Python 任务快照 | 已经向任务系统确认了哪些回执 |

工单写入和任务确认之间有一个真实的失败窗口。`APPROVING` 表示已经进入审批流程，工单可能尚未写入，也可能已经写好、只差确认。不要把空的 `receipts` 直接解释为没有工单。

## 在纸面上模拟一次回包丢失

以下纯 Python 程序模拟两边的记录，用字典替代 Java 唯一键，用固定票号替代实际生成的随机值。输入直接采用调查后的建议，便于只观察状态和写入次数。实际服务的并发控制与持久化见[一致性设计](./consistency)和[业务实现](./business)。

```python [approval_replay.py]
rows = [("A17", "review"), ("T30", "unknown"), ("P40", "presale")]
task = {"id": "J1", "status": "WAITING_APPROVAL", "receipts": []}
tickets = {}

def approve(lose_reply: bool):
    if task["status"] == "SUCCEEDED":
        return task["receipts"]
    if task["status"] not in {"WAITING_APPROVAL", "APPROVING"}:
        raise ValueError("当前状态不允许审批")
    targets = [order for order, state in rows if state == "review"]
    if not targets:
        raise ValueError("没有待复核订单")

    task["status"] = "APPROVING"
    numbers = []
    for order in targets:
        key = ("alice", task["id"], order)
        if key not in tickets:
            tickets[key] = f"T-{len(tickets) + 1}"
        numbers.append(tickets[key])

    if lose_reply:
        raise TimeoutError("写入后没有收到确认")
    task.update(status="SUCCEEDED", receipts=numbers)
    return numbers

try:
    approve(True)
except TimeoutError:
    print(task["status"], len(tickets), task["receipts"])

print(approve(False), task["status"], len(tickets))
print(approve(False), task["status"], len(tickets))
```

```text
APPROVING 1 []
['T-1'] SUCCEEDED 1
['T-1'] SUCCEEDED 1
```

第一次打印时，Java 侧已经有一张工单，任务侧没有票号。第二次执行命中已有业务键，确认票号后任务结束。第三次直接读取成功快照。两次恢复路径不同，但都没有增加工单。

这里的键把幂等范围限定在同一用户、同一任务、同一订单。若业务规定“相同订单在同一售后周期内只能有一张未结工单”，还要用售后周期等业务字段重新定义唯一范围。仅换一个新任务号，就会绕开课堂示例中的去重范围。

## 把设计转化为调试路线

| 现象 | 第一个检查点 |
|---|---|
| 同键重放得到不同任务号 | 身份、原始请求和 `Idempotency-Key` 是否保持一致 |
| T30 也被加入工单 | `results` 是否保留 `unknown`，Java 是否只取 `review` |
| 任务停在 `APPROVING` | Java 工单是否已写入，确认请求是否到达 Python |
| 重试后票号变化 | H2 是否沿用原库，用户、任务和订单是否一致 |

下一步在 IDEA 打开业务工程，依次阅读 `TaskController` 和 `Tickets`。在 PyCharm 打开 `hybrid/worker.py` 和 `hybrid/approval.py`，把每次落库的位置与上面五类记录对齐。最后用 `verify_hybrid.py` 验证端到端行为。

::: details 自测 · 如果三笔结果全是 unknown，任务能成功结束吗？
可以。调查流程完成且没有可审批订单时，任务可以是 `SUCCEEDED`。它表示调查已交付。业务上发放仍然未知，也没有工单可审批。HTTP 本身调用失败时要另看执行失败与重试路径。
:::

::: details 面试追问 · 如果 Java 落库后永久收不到确认怎么办？
需要监控停留在审批中的任务，按业务键查询工单并重放确认。若票号或订单范围冲突，转人工核查并保留审计记录。课堂工程展示同一审批的重放恢复，自动对账调度与真实服务授权还要在生产设计中补齐。
:::

## 自己动手

在 PyCharm 运行纸面模拟。给样本追加另一张需要复核的模拟订单 `X88`，让它与 A17 一起经过回包丢失。再把首次调用前的任务状态改为 `CANCELLED`。两次测试分别从干净进程开始。

::: details 展开参考解法与验收结果
第一次在定义 `rows` 后增加 `rows.append(("X88", "review"))`。预期第一次输出 `APPROVING 2 []`，之后两次都输出 `['T-1', 'T-2'] SUCCEEDED 2`。`X88` 只在本页模拟中有效。

第二次在 `try` 之前设置 `task["status"] = "CANCELLED"`。首次调用应抛出 `ValueError`，在 IDEA 或 PyCharm 的调试器中检查 `tickets` 仍为空。若已经写入，说明状态检查放得太晚。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [HTTP 202 的受理语义](https://www.rfc-editor.org/rfc/rfc9110.html#name-202-accepted) · [关系库唯一约束与主键](https://www.postgresql.org/docs/current/ddl-constraints.html) · [综合联调与故障回放](./workshop)
