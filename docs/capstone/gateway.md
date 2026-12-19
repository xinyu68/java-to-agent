# 设计统一的模型调用层

同事在 10:05 询问 REC-017。账户扣减成功，业务侧查询成功但暂时没有记录。模型服务恰好返回 503。现在有两个独立的问题。

- **能否判定订单状态？** 能。两侧都返回了可信结果，程序可以应用当日的 15 分钟规则。
- **还能否根据问题自动安排说明顺序？** 可以先退回固定模板。保留模型不可用的记录，以便事后核算。

若坏掉的是业务查询，结论就会变成 `unknown`。即使模型完全正常，也不能把“没有收到响应”翻译成“该订单缺单”。这一章要把这两条故障路径分开。

## 先约定调用者可以信任什么

为每个调查任务创建一个 `Gateway`。它暂存本次请求的模型调用次数、可确认的用量和最终采用的路径。不要把带计数器的实例做成全局单例。两个同时发起的调查会争用同一个数字。

| 记录 | 含义 | 最容易误读的地方 |
|---|---|---|
| `model=offline` | 只走本地策略 | 不能拿这组延时当成线上推理耗时 |
| `model=live` | 已调用配置的模型端点并采用输出 | 用模拟传输测试时，仍要注明没有接触真实供应商 |
| `model=fallback` | 模型路径不可用或输出没通过校验 | 还要核对事实是否完整 |
| `attempts` | 请求模型接口的尝试次数 | 两次尝试可能属于一次选路 |
| `tokens=0` | 本次没有发出模型请求 | 离线和未配置密钥的降级都可能是 0 |
| `tokens=None` | 没有可信的完整用量 | 统计成本时不能用 0 替代 |

如果你熟悉 Java，可以把它想成“每次业务请求自己的统计对象 + 一个模型适配器”。教学实现为了清楚表达资源何时关闭，每次调用使用独立客户端。高并发场景可以复用连接池，统计对象仍要逐任务隔离。

## 看一次真实请求怎样组装

下面是 `reconcile/gateway.py` 中的实例方法。`schema` 是本轮期望的 Pydantic 类型，`instruction` 来自程序，`payload` 装用户问题或已核实的证据。`POLICY` 是固定指令。它们的构造见[下一章](./context)。

<<< @/../examples/reconcile/gateway.py#request

顺着一次失败往下读。

1. 没有模型名或密钥时，先抛出配置错误。上层接住后降级，`attempts` 保持 0。
2. 关闭 SDK 内置重试。外层最多尝试两次，只在连接失败、超时或示例列出的临时错误上重试一次。参数错误 400 立即交给上层。
3. 首次失败后，服务端是否完成过生成无法确认。即使第二次成功，也保留 `tokens=None`，避免把残缺记录当完整用量。
4. 客户端离开 `with` 块就关闭。遇到拒答、空选项或结构解析失败，不把残缺输出提交给报告页面。

这里用的是 [OpenAI Python SDK 的结构化解析入口](https://developers.openai.com/api/docs/guides/structured-outputs)。兼容服务还需要支持所选模型的 Chat Completions 和 JSON Schema。接口地址能连通，无法单独证明服务接受这个约束。

::: warning 一次超时与整个任务的时限
`timeout=8` 是客户端网络超时配置，不能承诺整条调查 8 秒内完成。一次调查可能先选工具，再生成报告，两处都可能发生重试。固定的短等待只方便演练，接入真实限流策略后还需要尊重服务端的等待提示，按剩余总预算决定是否继续。
:::

## 在 PyCharm 制造两种故障

在[配套工程](/workshop.zip)的项目根目录新建 `exercise_13.py`，使用 Python 3.12 环境。右键运行。数据写进临时目录，不需要配置模型，也不需要先启动 Web 服务。

```python [exercise_13.py]
from pathlib import Path
from tempfile import TemporaryDirectory

from reconcile import agent, ledger

with TemporaryDirectory() as folder:
    db = Path(folder) / "exercise.db"
    ledger.seed(db)
    for fault in ("", "model", "timeout"):
        task = agent.investigate(db, "REC-017", "10:05", fault=fault)
        print(task["status"], task["model"], task["attempts"], task["action"])
```

```text [离线输出]
wait offline 0 10:15 起复查
wait fallback 0 10:15 起复查
unknown offline 0 请人工复核
```

第二行是程序主动注入故障，确实没有发 HTTP 请求。想检查 SDK 遇到错误时的实际调用次数，运行 `tests/test_reconcile_agent.py` 中的 `test_bounded_sdk`。它在 HTTP 传输层返回模拟状态码，400 对应一次尝试，503 对应两次。给 `self.attempts += 1` 打断点，可以看到计数发生在发请求之前。

## 选做一次真实调用

只使用合成样本。在 PyCharm 当前脚本的 **Run → Edit Configurations → Environment variables** 中设置 `RECON_MODEL`、`RECON_API_KEY`，使用其他兼容端点时再设置 `RECON_BASE_URL`。不要把密钥写入脚本或共享运行配置。

将上面的循环替换为以下代码，保留它外面的临时目录与初始化。运行会把选定内容发给配置的服务，可能产生费用。故障演练和自动化测试都不需要这一步。

```python
task = agent.investigate(db, "REC-017", question="何时到账", live=True)
print(task["model"], task["attempts"], task["tokens"])
print(task["summary"])
```

`agent` 模式最多有两处决策使用模型，每处最多两次尝试。实际调用次数与用量以返回值为准。看到 `fallback` 时，先看尝试次数，再查端点能力和响应结构。不要把包含授权头的完整请求复制进报告。

::: details 自测 · 第二次请求成功返回 137 个 token，为什么总用量仍可能未知？
第一次请求在客户端超时，服务端可能已经执行。137 只能解释第二次响应。完整统计应把未确认的请求单独标记，需要时再与服务端用量记录核对。
:::

::: details 动手题与参考解法 · 400 和 429 都要重试吗？
在 `test_bounded_sdk` 的参数中增加 `(429, 2)` 和 `(401, 1)`，分别预测结果再运行。按本例的演练策略，429 进入短等待并尝试一次，401 或 400 保持请求参数不变通常无法恢复，直接走降级。再把服务端响应改为始终 503，验收点是次数不会超过两次，且排查结论仍为 `wait`。
:::

延伸阅读 · [SDK 的重试和超时配置](https://github.com/openai/openai-python#retries) · [结构化报告](./report)

**让大模型参与异常分析 · 13 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
