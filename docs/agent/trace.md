# Agent 执行追踪与成本控制

同一笔调查执行了两次模型请求，第二次连接断开，没有拿到 token 用量。已知第一笔花了 0.00092，预算为 0.003。现在能再给第三次请求预留 0.001 吗？

先分别回答两个问题。哪些调用已经发生，哪些调用的费用可以确认？只要第二次可能已经计费，就不能把第一笔的金额当作任务总费用。

## 让一条轨迹能回答具体问题

在 Java 里排查一次 RPC 重试，通常需要请求号、调用目标、尝试次数和时间。Agent 在一次用户请求内可能还会交替调用模型和工具。记录时先想清楚每个编号的作用范围。

| 维度 | 例子 | 用途 |
|---|---|---|
| task | t1 | 串起创建、复核和重启恢复 |
| request | r1 | 这一次处理的统计范围 |
| step | model 或 tool | 区分模型用量和工具耗时 |
| attempt | 1、2 | 本实验按请求内的模型发送顺序编号，每次发送都分配新号 |
| ms 与状态 | 210、成功或超时 | 定位哪一步在等待 |
| input、output | 300、40 | 模型实际返回的计量值，缺失时保留未知 |

一次逻辑动作可能重试，实际系统可以再记录 call_id 关联同一动作的不同尝试。`try_agent_runtime.py` 中的 `query_delivery#2` 是**某个工具**的第二次尝试，不能直接拿这个数字跨工具去重。本章用 `(request, attempt)` 定位模型记录，假设每次实际发送都生成一条最终记录。

综合服务 `GET /agent/tasks/{task}/trace` 返回 plan、tool、decision 等事件。打开 `agent/flow.py` 找到 `observe`，其中的 `event("tool", name=name, ms=ms)` 只记录了本地读取名称和耗时。审批后还可能出现 approval、recheck 或 ticket。本地选路脚本没有模型账单。下面另造两次模型调用的用量样本，不能从工具耗时推算 token。

## 手算一笔完整账单

假设每百万输入 token 费用为 2，每百万输出 token 费用为 8。所有价格都是练习数字，不对应任何供应商报价。两次模型请求之间有一次只读工具调用。

| 请求 | 动作 | 尝试 | 毫秒 | 输入 | 输出 | 本次模型费用 |
|---|---|---:|---:|---:|---:|---:|
| r1 | model | 1 | 210 | 300 | 40 | 0.00092 |
| r1 | tool | — | 35 | — | — | 单独记录工具成本 |
| r1 | model | 2 | 180 | 430 | 60 | 0.00134 |

第一次费用为 `(300 × 2 + 40 × 8) / 1,000,000 = 0.00092`。第二次为 `(430 × 2 + 60 × 8) / 1,000,000 = 0.00134`。两次有重叠上下文也要按每次返回的实际计量累加。合计输入 730、输出 100，模型费 0.00226。剩余 0.00074，不足以预留 0.001。

三个动作严格串行，所以样本总耗时为 425 毫秒。并行场景要看实际起止时间和关键路径，人工等待时长应另列。遇到缓存输入、不同模型或其他计费项，也要按费率分类。

## 缺用量时怎样保留已知部分

先独立写出 `can_reserve(bill, extra, limit)`。`bill["known"]` 是已确认小计，`bill["total"]` 在任一尝试缺用量时为 None。给它下面三笔数据，预测返回值。

```python [在自己的文件中补全函数]
from decimal import Decimal

def can_reserve(bill, extra, limit):
    raise NotImplementedError

extra, limit = Decimal("0.001"), Decimal("0.003")
assert can_reserve({"total": Decimal("0.002")}, extra, limit)
assert not can_reserve({"total": Decimal("0.00226")}, extra, limit)
assert not can_reserve({"known": Decimal("0.00092"), "total": None}, extra, limit)
```

::: details 对照解法 · 为什么要显式检查 None？
```python
def can_reserve(bill, extra, limit):
    return bill["total"] is not None and bill["total"] + extra <= limit
```

第一笔刚好用完预算，允许预留。第二笔预算不足，第三笔总额未知，都应拒绝。`if bill["total"]` 会把合法的零费用也拦下。费率和额度用字符串构造 Decimal，类似 Java 中按十进制字符串构造 BigDecimal。见 [Python 3.12 Decimal](https://docs.python.org/3.12/library/decimal.html)。
:::

## 在 PyCharm 对比完整与缺失用量

打开[配套工程](/workshop.zip)中的 `document-workshop`，选择 Python 3.12，运行 `agent_labs/a24_trace.py`。只用标准库，不调用模型。

<<< @/../examples/agent_labs/a24_trace.py [agent_labs/a24_trace.py]

```text
425 已知 0.00226 缺失 [] 总费用 0.00226 能否再预留 0.001 False
425 已知 0.00092 缺失 [2] 总费用 未知 能否再预留 0.001 False
```

在 `missing.append(attempt)` 打断点，第二组会在第 2 次模型发送处停下。`known` 保留第一笔费用，`ms` 已经累计到 425。第二次缺少任意一项用量，都把整次费用暂列为未知。工具没有 input 和 output 字段很正常，不能当成模型缺用量。

本例还拒绝同一请求下重复的模型尝试号。如果上报系统可能重复投递，生产中应凭可信的事件 ID 去重并核对内容。若一整条尝试记录都丢了，只看最终账单很难发现，发送前还需要保存预留或开始事件，与结束事件核对。

## 动手验收

把预算改为 0.004，比较两组结果。再把第二次输入从 430 改成 1430。最后复制第一条模型记录，只把 request 改成 r2，观察 r1 的结果是否改变。

::: details 展开预期结果
第一次修改只有完整账单能预留。第二次修改多出 1000 输入，完整费用变成 0.00426，已经超过预算。r2 不参与 r1 的累计。把 r2 改回 r1 会触发尝试编号重复。可在 `tests/test_agent_practice.py` 单独运行 `test_cost` 核验缺一项、未知值和预算恰好用完的情况。
:::

::: details 面试追问 · 两个并发调用同时抢最后一份预算怎么办？
把“检查余额并占用额度”做成原子操作，成功后再发送。完成后按真实用量结算。超时无用量时保留待核对金额，按请求号对账。这一页的函数只做单次判断，无法提供并发保护。
:::

在途查询的取消、超时和清理实验见[执行控制](./limits)。记录轨迹时优先保留动作、状态、时长、用量和脱敏证据编号。上传到追踪服务前明确授权和保留期限，不需要为本地实验开通外部服务。

**Agent 服务化与工程实践** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [轨迹评估](https://docs.langchain.com/langsmith/trajectory-evals) · [LangGraph 流式事件](https://docs.langchain.com/oss/python/langgraph/streaming)
