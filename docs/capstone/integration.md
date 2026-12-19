# 打通 Java、Python 与 MCP 调用链

你在工作台里看到了「暂无记录」。怎样证明这句话来自 Java 服务的一次成功查询？把依赖停掉再查一次。如果结论完全一样，就应怀疑根本没有用到远端，或者某层悄悄把异常替换成了空数组。

## 一条订单，三条可切换的路径

在 PyCharm 的 `main_reconcile.py` 运行配置调整下面的环境变量，每次修改后重新启动。只使用合成订单。Java 的启动步骤见[上一章](./java)。

| `RECON_JAVA_URL` | `RECON_MCP` | 实际业务读取路径 |
|---|---|---|
| 不填 | 不填 | 直接读取本地筛选后的业务行 |
| `http://127.0.0.1:8023` | 不填 | 调查图 → HTTPX → Java 只读快照 |
| `http://127.0.0.1:8023` | `1` | 调查图 → MCP 客户端 → 课堂工具服务 → HTTPX → Java |

打开 [工作台配置检查](http://127.0.0.1:8022/api/health)。第三种配置应看到 `business` 为 `java`，`mcp` 为 `true`。这是配置验证，实际调用还要看下面的反例。

## 同一个签名，两个协议

<<< @/../examples/reconcile/app.py#run [reconcile/app.py]

外层在一次调查开始时构造查询函数，把当次快照号和链路上下文一起捕获。这样模型不能传入另一个租户或者偷偷换服务地址。使用 MCP 时，`via_mcp` 再包一层相同签名的函数。

<<< @/../examples/reconcile/java.py#client [reconcile/java.py]

调用者无需理解 CSV，正常只接到 `list[dict]`。读超时、连接失败、状态码异常、列不全或响应订单不符，都会归为本次业务结果不可信。`TimeoutError` 在练习里代表这个上层信号，原异常保留在 `__cause__`。若要给不同错误分别告警，应在适配层分出具体类型。尤其不能对 403 和 409 盲目重试。

注意 `connect=0.5` 针对连接阶段。HTTPX 的各阶段超时并不保证整次排查在 1.5 秒结束。外层还包含图调度、可选 MCP 回环、规则检索与生成时间。

## 为什么复用工具时还要校验结果

假设请求 REC-017，却得到了一条确实存在的 BZ-018。即使 CSV 列齐全且金额格式也通过了校验，证据仍然属于另一笔订单。客户端检查列名、侧别和时刻，图还会确认金额类型、可见时间与凭证。MCP 的输入结构可以限制形式，无法代替对结果归属的检查。

课堂回环按次创建并关闭，便于复现断连。若要长期提供工具服务，需要独立进程、可验证身份、连接复用和可取消的调用预算。批量对账仍使用本地快照，**只有单笔排查**切换业务查询来源。

## PyCharm 动手 · 运行故障对照

1. 保持两端运行，右键 `verify_reconcile_stack.py`。它向本机工作台提交几笔教学任务，检查两侧证据、历史回放和重复复核，打印一条 trace 标识。
2. 在 Java 运行窗口搜索同一个标识。它来自 Python 创建的 OpenTelemetry 上下文，通过 `traceparent` 传递。这里做了日志关联，没有配置集中式追踪后台。
3. 停止 Java，保持工作台运行。再查 REC-017、10:12。页面应给出 `unknown`，差额为空。恢复 Java 后新建一次调查，才应是 `matched`。
4. 希望不动现有服务时，右键运行 `tests/test_reconcile_java.py`。它使用临时文件夹与空闲端口，自动运行直连和 MCP 两条路径。缺少 `javac` 时测试会标为跳过。

::: details 自测与参考解法 · 为什么要加版本不一致的用例
仅断网无法发现「HTTP 200 但读到上一批数据」。临时测试会先验证正常响应，再使快照版本不可接受。下面是脱离服务也能写的最小断言。

```python
def classify(code, rows):
    if code != 200:
        return "unknown"
    return "visible" if rows else "empty"

assert classify(200, []) == "empty"
assert classify(409, []) == "unknown"
assert classify(503, []) == "unknown"
```

这段练习假设 200 响应已完成结构校验。把 409 分支改为返回空数组，第二个断言就应失败。
:::

延伸阅读 · [HTTPX 分阶段超时](https://www.python-httpx.org/advanced/timeouts/) · [OpenTelemetry Python 上下文传播](https://opentelemetry.io/docs/languages/python/propagation/)

**Java 与 Python 联调及工作台 · 22 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
