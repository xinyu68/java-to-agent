# 打通 Java、Python 与 MCP 调用链

你在工作台里看到了「暂无记录」。怎样证明这句话来自 Java 服务的一次成功查询？同一笔订单在 Java 正常查空、版本过期和服务失联时，三次页面上都可能没有业务凭证。关键是分清这次有没有得到可信的答复。

## 一条订单，三条可切换的路径

下表是 PyCharm 中 `main_reconcile.py` 的三种启动配置，示例都使用合成订单。Java 的启动步骤见[上一章](./java)。

| `RECON_JAVA_URL` | `RECON_MCP` | 实际业务读取路径 |
|---|---|---|
| 不填 | 不填 | 直接读取本地筛选后的业务行 |
| `http://127.0.0.1:8023` | 不填 | 调查图 → HTTPX → Java 只读快照 |
| `http://127.0.0.1:8023` | `1` | 调查图 → MCP 客户端 → 课堂工具服务 → HTTPX → Java |

[工作台配置检查](http://127.0.0.1:8022/api/health)在第三种配置下显示 `business` 为 `java`，`mcp` 为 `true`。这是配置验证，实际调用还要看下面的反例。

## 同一个签名，两个协议

<<< @/../examples/reconcile/app.py#run [reconcile/app.py]

外层在一次调查开始时构造查询函数，把当次快照号和链路上下文一起捕获。这样模型不能传入另一个租户或者偷偷换服务地址。使用 MCP 时，`via_mcp` 再包一层相同签名的函数。

<<< @/../examples/reconcile/java.py#client [reconcile/java.py]

调用者无需理解 CSV，正常只接到 `list[dict]`。读超时、连接失败、状态码异常、列不全或响应订单不符，都会归为本次业务结果不可信。这里统一抛出的 `TimeoutError` 代表上层无法取得可信答复。适配器会在转换异常之前先将分类写入 `diagnostics`。尤其不能把 403 和 409 当作网络抖动直接重试。

注意 `connect=0.5` 针对连接阶段。HTTPX 的各阶段超时并不保证整次排查在 1.5 秒结束。外层还包含图调度、可选 MCP 回环、规则检索与生成时间。

## 为什么复用工具时还要校验结果

假设请求 REC-017，却得到了一条确实存在的 BZ-018。即使 CSV 列齐全且金额格式也通过了校验，证据仍然属于另一笔订单。客户端检查列名、侧别和时刻，图还会确认金额类型、可见时间与凭证。MCP 的输入结构可以限制形式，无法代替对结果归属的检查。

课堂回环按次创建并关闭，便于复现断连。若要长期提供工具服务，需要独立进程、可验证身份、连接复用和可取消的调用预算。批量对账仍使用本地快照，**只有单笔排查**切换业务查询来源。

## 把 REC-019 的四份记录并排放

本机联调选择经 MCP 读取 Java 的路径。输入是 REC-019、10:05、“只查别提交”。下面按字段节选一次请求，省去每次都会变化的编号。工作台用流式接口接收进度，接口测试可用 `POST /api/investigate` 直接拿完整结果。分别发起两次会产生两个任务，要复查同一份结果应沿原任务号导出。

| 查在哪里 | 这笔记录能看到什么 | 还不能推出什么 |
|---|---|---|
| 工作台任务详情 | `duplicate`、待复核 | 究竟哪一侧重复 |
| `GET /api/tasks/{task_id}/export` | TX-019-A、TX-019-B、BZ-019，R04-v1，意见为空 | 业务侧是否真的经过 Java |
| 该批次的只读快照与 Java 请求 | 业务侧只有 BZ-019，10:02 可见，10 000 分。请求带相同任务号与快照版本 | 账户侧是否有两笔 |
| 响应的 `diagnostics` | `mcp:business → java:http_200 → mcp:ok` | 金额相等是否可以免复核 |

补上账户侧两条各 5 000 分的凭证，才能解释为什么差额为零仍待复核。此时重复点击“导出”只读历史。若重新查一次，即使结果相同也要用新任务号串起这四处。即使知道快照版本，也不能用它代替任务号，同一快照可被许多调查读取。

## 同一个 unknown，值班人员该去哪里查

先看一笔真实的本机联调。工作台调查 REC-017 在 10:12 的“回放到账”。整个过程使用合成数据和离线报告，三段服务之间实际发送了请求。

```text [同一份报告节选，编号仅展示前八位]
task_id      0382d363…
trace_id     897d6903…
diagnostics  mcp:business → java:http_200 → mcp:ok
tools        business → account → rules → visibility
evidence     TX-10086、BZ-017
rule         R01-v1
extra_rule   R08-v1
state        DONE
```

`task_id` 是业务任务号，页面上的进度、恢复和导出都用它。`trace_id` 是这次请求的链路编号。服务端为每次调查绑定专用的读取函数，经过本机 MCP 调用时仍使用同一份诊断列表。工具入参仍只有订单和查询时刻。HTTPX 在发给 Java 的请求上附带 `X-Investigation-Id` 与 `traceparent`，并检查 Java 是否原样返回了任务号。Java 日志、页面详情和导出的两个编号在这次联调中一致。

| 条件 | 诊断中间一项 | 业务结论 | 下一步 |
|---|---|---|---|
| 10:05 收到正确版本、只有表头 | `java:http_200` | `wait` | 已确认查空，按 10:15 复查 |
| 快照版本不匹配 | `java:http_409` | `unknown` | 核对发布批次和文件版本 |
| 读取阶段注入 HTTPX 超时 | `java:timeout` | `unknown` | 看请求时限和服务耗时 |
| Java 进程停止，连接失败 | `java:transport` | `unknown` | 核对监听端口及进程 |
| 工作台直接模拟超时 | `simulation:timeout` | `unknown` | 故障在图内注入，未发 Java 请求 |

后四种情况都不能计算确定差额。409 来自真实独立 Java 进程，读取超时来自 `httpx.ReadTimeout` 替身。后者验证了异常分类，不能说明网络真的等了 1.5 秒。经 MCP 调用时，读取失败后还有 `mcp:unavailable`。只看最后一个标记就会把根因丢掉。

延伸阅读 · [HTTPX 分阶段超时](https://www.python-httpx.org/advanced/timeouts/) · [OpenTelemetry Python 上下文传播](https://opentelemetry.io/docs/languages/python/propagation/)

**Java 与 Python 联调及工作台 · 22 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
