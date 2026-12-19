# Java 与 Python 分布式链路追踪

Java 入口返回 202 只用了几十毫秒，用户却等了好几秒才看到结果。在入口日志里找不到慢调用，因为真正的工作发生在 HTTP 请求结束以后。解决这个问题要把异步任务的两段执行关联起来。

<HybridLab mode="trace" />

先在实验里断开一次队列传播，再恢复它。图上的时间是教学数据。对比两次的业务结果与链路形状，注意观察“任务照常完成，但追踪已经断了”的情况。

## 读懂一行 traceparent

```text [W3C 版本 00 示例]
00-11111111111111111111111111111111-2222222222222222-01
│  └────────── trace-id ──────────┘ └─ parent-id ─┘  └ flags
版本
```

同一条链路携带 32 位十六进制的 trace-id。每个 Span 有自己的 16 位 span-id。发送下一个请求时，把当前 Span 的编号写成下游看到的 parent-id。尾部 01 设置采样标志，最终能否在平台中查到还取决于采集、导出和保留配置。

| 标识 | 示例 | 可以回答 |
|---|---|---|
| task_id | 调查任务 J1 | 用户关掉页面后该查哪个任务 |
| trace-id | 上面的 32 个 1 | 同一条执行路径跨过哪些进程 |
| span-id | 一次订单调查的局部编号 | 哪个父步骤下耗时增加 |
| attempt | 2 | 是第几次领取任务，是否发生接管 |

## 把上下文放进任务表

Java 过滤器检查课堂使用的版本 00 头，缺失或不合法时生成新的追踪值。Python 从请求中提取上下文，在 `submit` Span 内保存新的载体。以下是实际调用次序的节选。

```python [提交与领取的配对操作]
ctx = wire.extract(dict(request.headers))
with telemetry.start_as_current_span("submit", context=ctx):
    carrier = {}
    wire.inject(carrier)
    # 此时将 carrier 与任务一起提交

# 后续由 Worker 读回任务
parent = wire.extract(job["carrier"])
with telemetry.start_as_current_span("investigation", context=parent):
    with telemetry.start_as_current_span("inspect_order"):
        headers = {}
        wire.inject(headers)
        # 把 headers 传给 Java 订单查询
```

只把需要的传播字段写入任务，避免将 Authorization、Cookie 或整个请求体附在追踪上下文里。线程本地变量无法跨过数据库队列。`wire.extract` 负责把持久化的上下文重新接回 Worker。

本例 Python 端创建真实 OpenTelemetry Span，Java 端只做头部透传和响应头关联，没有为 Java 安装自动探针。日志加上单元测试中的内存导出器足以验证传播。要得到完整的两端瀑布图，还要给 Java 入口和客户端增加埋点，并配置两端的导出器与后端。

## 自己生成一条可检查的链路

下面的脚本不依赖已启动的服务，在有教学依赖的 PyCharm 解释器里即可运行。每次生成的具体编号不同，布尔关系相同。

```python [trace_pair.py]
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from production.telemetry import tracer, wire

exporter = InMemorySpanExporter()
telemetry = tracer(exporter)
carrier = {}
with telemetry.start_as_current_span("submit"):
    wire.inject(carrier)

with telemetry.start_as_current_span("investigation", context=wire.extract(carrier)):
    pass

submit, worker = exporter.get_finished_spans()
print(submit.context.trace_id == worker.context.trace_id)
print(worker.parent is not None and worker.parent.span_id == submit.context.span_id)
```

```text
True
True
```

只测第一行会漏掉错误的父子关系。确认第二行也为真，才能说明 Worker 直接延续了提交 Span。父 Span 已经结束不会阻止它成为后续步骤的上下文来源。

## 查慢任务时从哪里开始

先用任务号查保存的原始 trace-id，再对齐领取时间与各单的调查耗时。排队很长而工具很快，优先检查 Worker 积压。只有一次 Java 调用慢，检查连接池等待和上游耗时。出现两个 investigation，结合 attempt 判断是否接管。并行调用的耗时不能直接相加当作用户等待时间。

::: details 自测 · 同一任务被客户端重新提交，为什么响应头和响应体中的追踪编号可能不同？
重放是一次新请求，Java 可以为它创建新链路。Python 找到原任务后返回第一次受理时保存的 trace-id。应通过 task_id 把重试请求与原调查关联，不能为了让两个编号相等而覆盖原始记录。
:::

::: details 面试追问 · 能把 trace-id 当成授权或幂等凭据吗？
追踪字段可以由调用方传入，不能证明身份、业务意图或授权。一个任务可能关联多条追踪链。鉴权、请求去重和追踪要各自有明确的依据。
:::

## 自己动手

在脚本两段 `with` 之间加入 `carrier.clear()`。再运行 `tests/test_hybrid.py` 的 `test_resume_and_propagate`，观察模拟进程中断后同一任务被领取两次的记录。

::: details 参考解法与验收
清空后输出两行 False。完整测试则断言 Java 查询发出的请求头与最初的 trace-id 一致，且两个领取轮次都能回到同一条链路。它还检查了 T30 没有被重复调查。业务恢复和追踪恢复需要分别验证。
:::

**跨语言系统的生产级工程问题** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [W3C Trace Context](https://www.w3.org/TR/trace-context/) · [OpenTelemetry Python 上下文传播](https://opentelemetry.io/docs/languages/python/propagation/) · [第九篇的 Span 实验](../production/tracing)
