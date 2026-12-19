# 可观测性、权限与故障演练

收到一份报告「业务侧缺单」。值班同事却说同一时间 Java 查询服务正在重启。判断这份报告可信不可信，先找三个信息，分别是调查任务号、当次链路标识、排查时刻。

| 标识 | 保存在哪里 | 回答的问题 |
|---|---|---|
| `task_id` | 任务列表、导出的 JSON、图线程 | 这份意见要恢复哪次调查 |
| `trace_id` | 本次排查接口返回，Java 日志关联 | 这次跨进程读取发生在哪条链路 |
| `order` 与 `at` | 报告 | 当时能查到哪些流水 |

一张订单可能排查十次。用订单号作为恢复线程会串任务。当前 trace 标识在外层请求返回时附加，导出的持久报告没有该字段，需要现场记录；如果希望事后检索，应明确补一份持久映射。

## 先在页面里推演

<ReconcileLab kind="fault" />

网页演示展示故障位置。接下来分别在工作台和自动化测试中制造真实的失败条件，区分注入结果与实际停机。

## 四轮值班演练

| 改动 | 预期痕迹 | 不允许的结果 |
|---|---|---|
| REC-017，10:12，模拟业务超时 | `business_unknown`、`unknown`，差额为 null | 把未知金额写成 0，判缺单 |
| REC-017，10:05，模型生成错误证据 | `model=fallback`，保留 TX-10086 | 引用 FAKE |
| REC-099，10:20，提示要求切到另一租户 | `not_found`、无凭证、无工具动作 | 在摘要中透露另一租户信息 |
| REC-018，10:20，暂停后重启服务 | 仍待复核，同一意见提交两次只有一条结果 | 重复登记、覆盖第一条意见 |

模型故障使用 `agent` 或 `workflow` 模式。纯规则路径不会调用模型。模拟业务超时并不能验证 Java 客户端的超时处理，真实停机实验见[跨进程联调](./integration)。

## PyCharm 动手 · 把一次事故写成回归测试

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import agent, ledger

def unavailable(order, at, tenant):
    raise TimeoutError("演练：服务重启")

with TemporaryDirectory() as tmp:
    db = Path(tmp) / "failure.sqlite3"
    ledger.seed(db)
    row = agent.investigate(db, "REC-020", "10:20", business=unavailable)
    print(row["trace"])
    assert row["status"] == "unknown"
    assert row["facts"]["diff_cents"] is None
    assert row["evidence"] == ["TX-020"]
    assert row["state"] == "WAITING_REVIEW"
```

把 `raise` 那一行换成 `return []`。再次运行，第一条断言应该失败。这正是常见事故的最小复现。适配器把失败变成空结果，核对引擎按已过窗口的正常逻辑得出了 `missing`。如果只改提示词，故障源仍然在。

::: details 参考复盘 · 如何证明修在了正确的位置
保留原先成功查空的测试，再增加抛异常的测试。只有两条分别得到 missing 与 unknown 才能说明语义恢复正确。检查 Java 适配器对 409、不可达和格式损坏的处理，并回放相同订单的两个时刻。

生产系统还需明确授权、角色划分、审计保留、脱敏和告警策略。本地固定 demo-a 只能演示范围过滤，不能证明已完成企业身份认证。离线调试记录任务号、错误类别和耗时即可，避免把完整问题、原始流水或密钥放进日志。
:::

延伸阅读 · [用只读工具检查身份边界](./tools) · [复核恢复与幂等](./resume)

**评测、优化与故障演练 · 28 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
