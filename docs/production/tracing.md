<script setup>
import ProductionLab from '../.vitepress/theme/ProductionLab.vue'
</script>

# OpenTelemetry 分布式链路追踪

上章已经知道“提交很快，任务却很慢”。现在要找到具体慢在哪一段。API 和 Worker 不在同一个进程里，不能指望 Python 的局部变量或 Java 的 ThreadLocal 自动跨过消息队列。

## 把一条调用关系拆开

Trace 表示一次关联调查，Span 表示其中有起止时间的一段工作。一个 Trace 可以容纳许多 Span，每段都有自己的编号。父子关系帮助我们定位是谁发起了这次工作。

下方复用第八篇的合成时间线。A17 和 T30 同时开始。请先猜测缩短哪条分支能降低整批延迟，再切换两个按钮。

<ProductionLab mode="trace" />

这份时间线展示并行时的关键路径。第 24 章为了精确保存每笔结果，让单个 Worker 顺序处理一批订单。两种执行方式的时间计算不能混用。

## 追踪上下文如何跨服务

1. API 创建 submit Span。`inject` 把当前追踪上下文写入载体，例如 HTTP 请求头、消息元数据或任务表的独立字段。
2. 提交事务完成，API 可以结束自己的 Span。任务的业务生命周期仍然继续。
3. Worker 读取载体。`extract` 从一个空的上下文开始解析，避免把上一份任务的上下文带进来。
4. Worker 创建 run Span，继续原来的链路。它内部的 delivery Span 继承当前执行上下文。

<<< @/../examples/production_labs/p18_tracing.py [production_labs/p18_tracing.py]

```text
已注入 True
链路数 1
父子关系 True
业务结论 unknown
```

程序使用真实 OpenTelemetry SDK 和内存导出器。两个 TracerProvider 在一个 Python 进程里模拟两个服务。验证的是头部传播、父子关系和业务属性。没有启动远程 Collector，也不要求你注册观测平台。

## 区分四种标识

| 标识 | 作用 | 何时复用 |
|---|---|---|
| task_id | 查任务状态 | 同一任务重试时 |
| 幂等键 | 判断提交是否重复 | 同一次用户提交的重发 |
| trace_id | 关联一次调查中的处理记录 | 本例中同一任务的接管与补查 |
| span_id | 区分每次具体操作 | 重试时创建新 Span |

`traceparent` 提供因果关联，不提供身份认证。不能凭它读取订单。跨越不可信边界时，使用应用自己的鉴权和传播策略，限制允许传递的字段。本项目只把自己生成的追踪载体写入任务记录。

## 从记录定位业务失败

即使网络请求和协议调用成功，T30 仍然可能返回 timeout。程序把业务结果单独记录为 unknown。如果只检索 HTTP 500，就看不到这类需要补查的任务。反过来，遭遇网络中断时应保留失败事件和尝试次数，避免伪造一个正常的空查询结果。

::: details 自测 · 两个 Span 有相同的 trace_id，能否证明它们直接相连？
不能。它们可能是兄弟节点。还需要比较子 Span 的父编号和目标父 Span 的 span_id。练习中两个条件都验证了。
:::

::: details 面试追问 · 一个 Worker 合并了来自多条请求的消息，怎样记录父子关系？
合并后的操作有多个来源。可以用独立 Span 表达批量操作，用 Span Link 关联每个来源。不能给一个 Span 随意指定多个直接父节点，也不要丢失每笔任务自己的编号。
:::

## 自己动手

在 PyCharm 运行 `production_labs/p18_tracing.py`。模拟消息队列丢弃 traceparent 的情况，观察新建了几条链路。

::: details 展开参考解法与验收结果
在 remote 赋值前加入 `headers.clear()`。原来的 run 现在可能没有父节点，要同时把父子关系的打印改成下面两行。

```python
parent = spans["run"].parent
print("父子关系", parent is not None and parent.span_id == spans["submit"].context.span_id)
```

预期依次为 False、2、False 和 unknown。传递失败不会改变业务结果，却使排查人员失去跨服务关联。
:::

**AI 可观测性与质量保障** · [本篇目录](../catalog#production) · [实验环境与复现](../reference#production)

延伸阅读 · [OpenTelemetry Python 埋点](https://opentelemetry.io/docs/languages/python/instrumentation/) · [上下文传播](https://opentelemetry.io/docs/languages/python/propagation/) · [Trace 和 Span Link](https://opentelemetry.io/docs/concepts/signals/traces/)
