<script setup>
import ProductionLab from '../.vitepress/theme/ProductionLab.vue'
</script>

# OpenTelemetry 分布式链路追踪

上章已经知道“提交很快，任务却很慢”。现在要找到具体慢在哪一段。API 和 Worker 不在同一个进程里，不能指望 Python 的局部变量或 Java 的 ThreadLocal 自动跨过消息队列。

## 把一条调用关系拆开

Trace 表示一次关联调查，Span 表示其中有起止时间的一段工作。一个 Trace 可以容纳许多 Span，每段都有自己的编号。父子关系帮助我们定位是谁发起了这次工作。

下方复用第八篇的合成时间线。A17 和 T30 同时开始。整批必须等两边都完成。较慢的分支决定了最早能结束的时刻，较快的分支再快一点也得等。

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
已注入 False
链路数 2
父子关系 False
业务结论 unknown
```

程序使用真实 OpenTelemetry SDK 和内存导出器。两个 TracerProvider 在一个 Python 进程里模拟两个服务。验证的是头部传播、父子关系和业务属性。没有启动远程 Collector，也不要求你注册观测平台。

第二次没有带上 `traceparent`。接活的 Worker 不知道谁发起了它，只能开始另一条链路。业务仍然返回 `unknown`。光看最后的结论，完全看不出关联已经断开。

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

::: details 两个 Span 有相同的 trace_id，能否证明它们直接相连？
不能。它们可能是兄弟节点。还需要比较子 Span 的父编号和目标父 Span 的 span_id。示例同时核对了两个条件。
:::

::: details 一个 Worker 合并了来自多条请求的消息，怎样记录父子关系？
合并后的操作有多个来源。可以用独立 Span 表达批量操作，用 Span Link 关联每个来源。不能给一个 Span 随意指定多个直接父节点，也不要丢失每笔任务自己的编号。
:::

## 用户只知道任务号，怎么定位第二次尝试

一次提交含 A17、T30、P40。API 保存追踪上下文后返回任务号。第一名 Worker 保存 A17 后故障退出，租期过去后第二名 Worker 接手。本地脚本 `verify_production_trace.py` 用两个子进程处理这两次尝试，时钟按测试设定推进。

1. 用当前账号按任务号查任务，拿到这次调查的 `trace_id`。重试保留它。
2. 在临时追踪文件中筛选这个编号。同一个 `submit` 下面有两个不同的 `investigation`。它们分别代表第一次和第二次领取。
3. 每个 `inspect_order` 的父编号指向某一次领取。用父编号找尝试，用批内位置找订单。位置从 0 开始，原任务中位置 1 才是 T30。

```text
尝试 1 批内序号 0 review
尝试 2 批内序号 1 unknown
尝试 2 批内序号 2 presale
```

这里节选脚本的前三行。T30 的业务证据是发放查询返回 `timeout`。它落在尝试 2，和尝试 1 在首单后中断是两件事。时间长短还得读对应记录的 `duration_ms`，不能从 `unknown` 推断网络慢了多少。

::: details 按父编号把三笔调查还原到两次尝试

<<< @/../examples/verify_production_trace.py#find [verify_production_trace.py · 按追踪编号查找]

每个进程写自己的临时文件。只导出指定字段，订单号留在有权限控制的业务记录中。文件随脚本结束清理。

<<< @/../examples/verify_production_trace.py#export [verify_production_trace.py · 本地导出]
:::

另一条入口 `verify_hybrid_trace.py` 在前面加了真实 Java HTTP 服务。Java 提交得到 202，回查仍能看到同一个追踪编号，T30 是第二次尝试处理的。这里核对了请求头与任务的关联，导出的 Span 来自 Python。Java 服务接入见[下一篇](../catalog#hybrid)。

## 值班记录，用户量没变，调用量却翻了一倍

先选一小段时间，按任务、领取次数和提供方尝试依次分组。假如一百个任务中，新增的请求都出现在同一轮领取之下，就先检查 SDK 的自动重试。如果领取次数也增加，继续查 Worker 退出、租约过期及完成记录有没有写入。某些请求只多了一个分支，还要定位是不是提示或工具版本改变了决策。

在[持续失败样例](./limits)里，`T4` 的外层编号一直是 1、2，只有内层从两次改为一次。再对照[Java 调查链](../hybrid/tracing)，审批重放沿用旧票号，领取次数没有增长。两种事件都可能让日志行数增加，不能用总行数代替真实的模型发送次数。

**AI 可观测性与质量保障** · [本篇目录](../catalog#production) · [实验环境与复现](../reference#production)

延伸阅读 · [OpenTelemetry Python 埋点](https://opentelemetry.io/docs/languages/python/instrumentation/) · [上下文传播](https://opentelemetry.io/docs/languages/python/propagation/) · [Trace 和 Span Link](https://opentelemetry.io/docs/concepts/signals/traces/)
