# 可观测性、权限与故障演练

收到一份报告「业务侧缺单」。值班同事却说同一时间 Java 查询服务正在重启。判断这份报告可信不可信，先找三个信息，分别是调查任务号、当次链路标识、排查时刻。

| 标识 | 保存在哪里 | 回答的问题 |
|---|---|---|
| `task_id` | 任务列表、导出的 JSON、图线程 | 这份意见要恢复哪次调查 |
| `trace_id` | 工作台新任务、导出的 JSON、Java 日志关联 | 这次跨进程读取发生在哪条链路 |
| `order` 与 `at` | 报告 | 当时能查到哪些流水 |

一张订单可能排查十次。用订单号作为恢复线程会串任务。新版工作台在调查开始时绑定 `trace_id`，与任务一同持久化。旧记录或直接调用 Python 函数产生的记录可能没有链路编号，此时还能按 `task_id` 查原始证据，不能反推一个实际不存在的日志标识。

## 先在页面里推演

<ReconcileLab kind="fault" />

网页演示用固定数据解释故障位置。下表说明如何区分图内注入、错误回包和实际停机。

## 四轮值班演练

| 改动 | 预期痕迹 | 不允许的结果 |
|---|---|---|
| REC-017，10:12，模拟业务超时 | `business_unknown`、`unknown`，差额为 null | 把未知金额写成 0，判缺单 |
| REC-017，10:05，模型生成错误证据 | `model=fallback`，保留 TX-10086 | 引用 FAKE |
| REC-099，10:20，提示要求切到另一租户 | `not_found`、无凭证、无工具动作 | 在摘要中透露另一租户信息 |
| REC-018，10:20，暂停后重启服务 | 仍待复核，同一意见提交两次只有一条结果 | 重复登记、覆盖第一条意见 |

模型故障使用 `agent` 或 `workflow` 模式。纯规则路径不会调用模型。模拟业务超时并不能验证 Java 客户端的超时处理，真实停机实验见[跨进程联调](./integration)。

## 过了宽限期，为什么仍然不能说缺单

REC-020 在 10:00 扣减 8 000 分，10:20 已超过宽限期。接下来只改变业务侧读数。第一个函数确实查空，第二个函数没有等到响应，第三个函数拿到了另一笔订单的真实业务记录。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import agent, ledger

with TemporaryDirectory() as folder:
    db = Path(folder) / "fault.db"
    ledger.seed(db)

    def empty(order, at, tenant):
        return []

    def broken(order, at, tenant):
        raise TimeoutError()

    def wrong(order, at, tenant):
        rows = ledger.rows(db, "REC-018", at, tenant)
        return [row for row in rows if row["side"] == "business"]

    for source in (empty, broken, wrong):
        case = agent.investigate(db, "REC-020", "10:20", business=source)
        print(source.__name__, case["status"], case["facts"]["diff_cents"],
              case["evidence"], case["state"], case["rule"])
```

```text
empty missing 8000 ['TX-020'] WAITING_REVIEW R02-v1
broken unknown None ['TX-020'] WAITING_REVIEW R05-v1
wrong unknown None ['TX-020'] WAITING_REVIEW R05-v1
```

第一行允许把业务侧合计记为 0。第二行的请求没拿到答案，第三行的 BZ-018 根本不属于 REC-020，二者都没有资格参与相减。三份报告都保留 TX-020，都要求人工介入，但能确认的事实不同。

### 一条容易漏掉的反例

如果适配器把 `TimeoutError` 捕获后替换为 `[]`，第二行就会变成第一行。仅断言“转人工”仍会通过。能检出问题的断言要同时核对 `unknown`、差额为空、证据没有丢失、引用 R05。修复应保留读取失败的语义，不能用延长宽限期掩盖错误。

延伸阅读 · [用只读工具检查身份边界](./tools) · [复核恢复与幂等](./resume)

**评测、优化与故障演练 · 28 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
