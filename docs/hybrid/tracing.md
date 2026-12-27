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

## 同一条链路，还要检查谁是谁的父节点

下面的脚本在一个进程里捕获两个 Span。第一个布尔值核对链路编号，第二个核对父编号。每次生成的具体编号不同，布尔关系相同。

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

::: details 同一任务被客户端重新提交，为什么响应头和响应体中的追踪编号可能不同？
重放是一次新请求，Java 可以为它创建新链路。Python 找到原任务后返回第一次受理时保存的 trace-id。应通过 task_id 把重试请求与原调查关联，不能为了让两个编号相等而覆盖原始记录。
:::

::: details 能把 trace-id 当成授权或幂等凭据吗？
追踪字段可以由调用方传入，不能证明身份、业务意图或授权。一个任务可能关联多条追踪链。鉴权、请求去重和追踪要各自有明确的依据。
:::

## 追踪编号相同，怎么证明 T30 没有重查

`test_resume_and_propagate` 固定提交 T30、D20。T30 写完后第一次领取中断。任务过期后接手的执行过程叫第二次 `investigation`。下图用短名字代替随机编号。

```text
submit S
├─ investigation W1（attempt 1）
│  └─ inspect_order，位置 0，T30 unknown
└─ investigation W2（attempt 2）
   └─ inspect_order，位置 1，D20 delivered
```

要证明这张图成立，先核对 W1 和 W2 的父编号都等于 S 的 Span ID，再看 W1 和 W2 自己的 ID 各不相同。两笔调查分别指向各自的 W。最后再看实际调用记录，`/order/T30` 只读一次。两个 Span 名字相同，并不能代替这几项检查。

## 一次 504 是发生在调查还是审批

另一组 `verify_hybrid_trace.py` 走真实的本机 Java 入口，复用[第九篇的三个追踪文件](../production/tracing)。这次按 A17、T30、P40 排列，A17 保存后故障退出。以下是一次记录的节选，随机编号已缩写。

```text
Java → Python 202 追踪一致
尝试 1 批内序号 0 review
尝试 2 批内序号 1 unknown
尝试 2 批内序号 2 presale
Java 回查 unknown 尝试 2
写入后中断 504 → APPROVING → SUCCEEDED，相同票号 T-6c9e…
同一任务与追踪编号，审批后票数 1
```

T30 是第二次领取时业务接口返回的 `timeout`。后面的 504 来自另一条写路径，出现在 Java 工单已写入、Python 尚未确认时。脚本沿用原任务编号和追踪头完成重放，领取次数仍是 2。审批动作没有触发第三轮调查。

Java 校验或生成追踪头，Python 导出提交和调查片段。票号来自业务回执。两边靠任务号核对，没有把票号原文写进追踪导出，也没有把 Java 日志当成已经采集的 Java Span。

**跨语言系统的生产级工程问题** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [W3C Trace Context](https://www.w3.org/TR/trace-context/) · [OpenTelemetry Python 上下文传播](https://opentelemetry.io/docs/languages/python/propagation/) · [第九篇的 Span 实验](../production/tracing)
