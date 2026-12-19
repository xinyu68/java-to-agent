# 定位性能瓶颈与模型成本

工作台第一份报告用了 2 秒，第二份只用了 60 毫秒。把两个数平均后写进简历，别人很难判断究竟优化了什么。先让两次请求的输入、模式和依赖一致，再区分首次启动、排队等待和真正执行。

## 先读懂计时范围

| 位置 | 计入哪些时间 | 漏掉什么 |
|---|---|---|
| 浏览器发起请求到首条事件 | 网络、排队、开始执行 | 后面尚未完成的步骤 |
| `agent.investigate` 的 `elapsed_ms` | 查询、图执行、检索、模型与检查点等 | 进入函数前的等待、最终投影提交、人工处理 |
| 浏览器到最终报告 | 请求、执行、传输、前端处理 | 人工复核后续操作 |

应用在单进程中串行保护导入、排查、复核和评测。若用户在跑 60 次调查的开发集对比时又发起一笔排查，第二笔很可能在等待这把锁。先量排队，再判断是否真的需要换模型。

## 给每个步骤标时间

把以下脚本放到项目根目录，运行后观察两次 `business`、`rules` 和 `report` 事件的间隔。只在这里注入一次 50 毫秒的人造依赖延迟。

```python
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
        marks = []
        start = perf_counter()
        def record(name):
            marks.append((name, round((perf_counter() - start) * 1000, 1)))

        task = agent.investigate(db, "REC-017", business=source, on_step=record)
        print(marks)
        print(task["status"], task["elapsed_ms"])
```

`business` 在调用前发出，`compare:wait` 在完成核对后发出。二者的时间差还包含调度和计算。第二轮通常会多出约 50 ms 的等待，但不能把整个间隔都归给网络。要精确归因，应在 `delayed` 入口和出口分别计时。

## 三种优化怎样验收

1. **减少重复建连。** 当前演示按次建立 HTTP 连接和可选 MCP 回环。频繁访问同一上游时，可尝试复用客户端。对比冷启动与预热后的多轮分布，检查关闭时有没有资源泄漏。
2. **减少不必要的推理。** 固定查询顺序已能满足需求时跳过模型选路。检查模型请求数和证据完整性。不要仅测首条进度事件，它可能先于模型请求发出。
3. **让缓存有明确作用域。** 条款缓存至少区分租户、日期、文档版本和索引配置。负结果会过期，10:05 的空结果不能遮住 10:12 已可见的流水。

## 用量不全时怎么报成本

本地选择器的 token 为 0。真实调用若缺失用量，程序可能返回 `None`，应报告未知。如果只取得总 token，也不能假设输入与输出单价相同。取到分项用量后，再按服务商对应时间、对应模型的计费口径换算。

```python
from decimal import Decimal

def cost(inputs, outputs, in_price, out_price):
    if inputs is None or outputs is None:
        return None
    return (inputs * Decimal(in_price) + outputs * Decimal(out_price)) / 1_000_000

print(cost(1000, 200, "2", "8"))
print(cost(None, 200, "2", "8"))
```

::: details 自测与参考值 · 怎样解释这两个输出
这里用每百万 token 为 2 和 8 个计价单位的虚构价格，第一项为 0.0036，第二项未知。若服务端另计缓存、工具或其他用量，还要分项加入。

动手时每种实现各跑五轮，单独标记首轮，按 `statistics.median` 汇总其余样本，并保留最慢一题的步骤轨迹。若优化后耗时降低但状态、引用或工具动作变错，仍应撤回。
:::

**评测、优化与故障演练 · 27 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
