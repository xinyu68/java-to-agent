# 定位性能瓶颈与模型成本

假设工作台第一份报告用了 2 秒，第二份只用了 60 毫秒。仅凭这两个数，无法判断究竟优化了什么。先让两次请求的输入、模式和依赖一致，再区分首次启动、排队等待和真正执行。

## 先读懂计时范围

| 位置 | 计入哪些时间 | 漏掉什么 |
|---|---|---|
| 浏览器发起请求到首条事件 | 网络、排队、开始执行 | 后面尚未完成的步骤 |
| `agent.investigate` 的 `elapsed_ms` | 查询、图执行、检索、模型与检查点等 | 进入函数前的等待、最终投影提交、人工处理 |
| 浏览器到最终报告 | 请求、执行、传输、前端处理 | 人工复核后续操作 |

应用在单进程中串行保护导入、排查、复核和评测。若用户在跑 60 次调查的开发集对比时又发起一笔排查，第二笔很可能在等待这把锁。先量排队，再判断是否真的需要换模型。

## 给每个步骤标时间

两组都查询 REC-017 在 10:05 的状态，第二组在业务读取里增加 50 毫秒等待。每组跑五次，首个样本单列，剩下四次取中位数。代码还保存了最慢一次调查的完整步骤。`perf_counter` 适合比较同一进程中的经过时间，`sleep` 只模拟等待。

```python
from statistics import median
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from reconcile import agent, ledger

with TemporaryDirectory() as tmp:
    db = Path(tmp) / "timing.sqlite3"
    ledger.seed(db)

    def delayed(order, at, tenant):
        sleep(0.05)
        return [r for r in ledger.rows(db, order, at, tenant)
                if r["side"] == "business"]

    for source in (None, delayed):
        records = []
        for _ in range(5):
            marks = {}
            start = perf_counter()
            def record(name):
                marks[name] = round((perf_counter() - start) * 1000, 1)

            task = agent.investigate(db, "REC-017", business=source, on_step=record)
            assert (task["status"], task["evidence"], task["rule"]) == (
                "wait", ["TX-10086"], "R02-v1"
            )
            gap = marks["compare:wait"] - marks["business"]
            records.append((task["elapsed_ms"], gap, marks))
        warm = records[1:]
        print(records[0][0], round(median(r[0] for r in warm), 2),
              round(median(r[1] for r in warm), 1))
        print(max(records, key=lambda r: r[0])[2])
```

| 本机样本 | 本组首次执行 | 后四次执行中位数 | 后四次从 business 到 compare 的中位间隔 |
|---|---:|---:|---:|
| 原始查询 | 43.05 ms | 30.01 ms | 1.2 ms |
| 额外等待 50 ms | 78.12 ms | 79.52 ms | 53.3 ms |

```text [各组最慢一次的部分事件，单位为从开始累计的毫秒]
原始查询  business 21.3 → compare:wait 22.4 → rules 22.9 → report:offline 30.7 → DONE 50.5
额外等待  business 17.2 → compare:wait 70.1 → rules 70.6 → report:offline 73.9 → DONE 94.1
```

这次本地回放中，状态、证据和主条款始终一样。回调里的 DONE 在结果写入后才出现，通常晚于任务内部记录的 `elapsed_ms`。两组共用进程和临时库，“首次”指该组第一笔，不代表全新机器的冷启动。

`business` 在调用前发出，`compare:wait` 在完成核对后发出。二者的时间差还包含调度和计算。第二轮通常会多出约 50 ms 的等待，但不能把整个间隔都归给网络。要精确归因，应在 `delayed` 入口和出口分别计时。

## 三个可能的瓶颈，怎样判断有没有改善

1. **减少重复建连。** 当前演示按次建立 HTTP 连接和可选 MCP 回环。频繁访问同一上游时，复用客户端可能节省建连时间。判断依据包括首轮与预热后的多轮分布，以及客户端关闭后能否释放连接。
2. **减少不必要的推理。** 固定查询顺序已能满足需求时跳过模型选路。检查模型请求数和证据完整性。不要仅测首条进度事件，它可能先于模型请求发出。
3. **让缓存有明确作用域。** 条款缓存至少区分租户、日期、文档版本和索引配置。负结果会过期，10:05 的空结果不能遮住 10:12 已可见的流水。

## 这一次请求花了多少钱

假设输入每百万 token 按 2 个计价单位，输出按 8 个计价单位，都是为了演示算式虚构的单价。1 000 输入和 200 输出一共是 `(1000 × 2 + 200 × 8) ÷ 1 000 000`。如果只有总数 1 200，就无法知道其中多少按较高的输出单价结算。

```python
from decimal import Decimal

def cost(inputs, outputs, in_price, out_price):
    if inputs is None or outputs is None:
        return None
    return (inputs * Decimal(in_price) + outputs * Decimal(out_price)) / 1_000_000

bills = [cost(None, None, "2", "8"), cost(107, 30, "2", "8")]
print(cost(1000, 200, "2", "8"))
print("已知部分", sum(value for value in bills if value is not None))
print("整单", "未核清" if None in bills else sum(bills))
```

```text
0.0036
已知部分 0.000454
整单 未核清
```

### 一次超时，一次成功

| 尝试 | 观察 | 能记录的用量 | 示例费用 |
|---|---|---|---|
| 首次 | 请求读超时 | 无法确认服务端处理到了哪一步 | 未知 |
| 重试 | 替身返回结构化响应 | 输入 107，输出 30，合计 137 | 0.000454 个假设计价单位 |
| 合计 | 两次尝试 | `known_tokens=137`，`unknown_attempts=1`，`tokens=None` | 未核清 |

三种口径需要分开。完全离线时没有发模型请求，已知实际调用为零。上表走了真实 SDK 的请求与重试代码，传输层使用本地替身，137 是回执样本，没有对应的供应商账单。真实付费环境本次未调用，缓存、工具和额外计价项还需要按相应账单核对。

工作台把已知部分和未核清任务数并排显示。只有成功尝试的总 token 时，工作台也不会自动推算输入和输出的费用比例。上面的金额单独使用测试回包中的分项计算。

::: details 同一份任务记录如何保留两次尝试

<<< @/../examples/tests/test_reconcile_agent.py#usage_test

:::

**评测、优化与故障演练 · 27 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
