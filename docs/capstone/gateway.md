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
| `attempts=0`、`tokens=0` | 本次没有发出模型请求 | 不能只凭 token 数推断是否调用 |
| `known_tokens` | 只对有回执的用量求和 | 可能少于真实总量 |
| `unknown_attempts` | 未拿到可靠用量的尝试数 | 有一个未知就不能报完整总量 |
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

## 一样是超时，报告为什么不同

下面的配套示例使用本机临时库。第一项正常，第二项模拟模型不可用，第三项模拟业务服务超时。输出依次是对账结论、生成路径、模型尝试次数、下一步。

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

第二行在模型请求以前注入故障，所以是 `fallback` 且尝试次数为 0。它仍有两侧查询结果，能用本地模板给出复查时间。第三行缺业务回执，模板也无法判断是否缺单。

## 一份报告，为什么出现两次用量记录

让固定工作流只生成一份报告，不需要模型选工具。下面来自真实 SDK 和本机模拟传输的组合，未请求外部模型。首次读取超时，第二次返回有效草稿与 137 个 token 的统计。

| 阶段 | 尝试 | 传输结果 | 已知用量 |
|---|---:|---|---:|
| Draft | 1 | APITimeoutError | 未知 |
| Draft | 2 | response | 137 |

`attempts=2`，`known_tokens=137`，`unknown_attempts=1`，`tokens=None`。客户端超时不能证明对方没有执行。第二次返回决定了本次能采用哪份草稿，不能补全第一次的计量。即使草稿后来被否决，也不能抹去已经得到的用量。

`usage` 是每次尝试的明细。`@property` 让下面几个计算结果可以像属性一样读取。`sum` 对布尔值求和时，成立一次算 1，因此可以直接统计未知次数。

<<< @/../examples/reconcile/gateway.py#usage

::: details 两次尝试来自同一份 Draft 的测试证据
`simulated_sdk` 将 SDK 的传输绑定到本机的 `mock` 函数。`live=True` 在此测试中只让程序经过 SDK 分支。读取测试库中的同一任务还会检查用量是否持久化。

<<< @/../examples/tests/test_reconcile_agent.py#usage_test
:::

## 收到错误码后还会再请求吗

同一项目的 `test_bounded_sdk` 固定为每次收到相同错误。400 和 401 各尝试一次。429 和 503 各尝试两次。四组最终都回退到模板，订单仍为 `wait`。这张记录描述本例的重试策略，其他服务的限流和超时设置可能不同。

::: details 可选 · 真实模型与离线示例的边界
独立调查通过 `agent.investigate(..., live=True)` 允许使用配置的模型。工作台是否启用还取决于它的运行配置。`RECON_MODEL`、`RECON_API_KEY` 与可选的 `RECON_BASE_URL` 由本机运行环境提供。密钥不能进入示例、截图或共享配置。真实调用会发送问题、筛过的事实与条款，可能产生费用。

一笔需要模型选工具再生成报告的 `agent` 调查，最多涉及两处模型决策，每处至多两次尝试。本文的实测仅包括离线策略和模拟传输。
:::

延伸阅读 · [SDK 的重试和超时配置](https://github.com/openai/openai-python#retries) · [结构化报告](./report)

**让大模型参与异常分析 · 13 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
