# 将已有 Java 接口封装为 Agent 工具

现在把视角切到 Worker。它想知道 A17 是否已经发放。Java 业务接口要求访问凭据，Agent 只应该看到一个参数 `order_id`。如何保留这个边界，又复用[第八篇的调查图](../multi/graph)？

## 先问一个老系统也能回答的问题

“查 D20 发放状态”已经有明确订单和固定数据源。直接点查询按钮，Java 8 的 `ClassroomFilter` 绑定教学身份，`OrderController.read` 核对归属，返回 `{"order_id":"D20","status":"sent"}`。示例为保持短小，把查询表放在 Controller 中。实际已有 Service 时，保留它的校验和数据库访问，适配器放在调用侧。

| 需求 | 从哪里进入 | 多付出的代价 |
|---|---|---|
| 页面查一笔 | 普通 Java 接口 | 直接处理状态码和响应 |
| Java 助手需要按需查询 | Spring AI 回调 → Java 查询 | 工具声明、参数校验、回执配对 |
| Python 调查图也要复用这项能力 | MCP Client → Java 21 工具服务 → Java 8 接口 | 工具发现、身份传递、超时与第二段网络 |

同一个 Java 团队也可以只用前两种。把工具暴露成独立服务的明确理由是有调用方需要跨进程复用或独立部署。只需查发放时，不值得让用户先等一次模型推理。

### 如果已有接口是 RPC

假设现有服务只接受调用上下文和订单号。适配层可以把预先校验的身份放进原有 RPC 上下文，固定服务与方法，从 DTO 取出订单编号和状态，核对后再返回。权限仍由服务提供方判断。超时要保留“尚未取得结果”，不能在适配层悄悄替换为空记录。这是接口设计示意，配套实验实际走 HTTP。

## 先确定 Agent 有哪些选择

| 工具名 | 由代码固定的目标 | 正常结果 | 遇到异常 |
|---|---|---|---|
| `query_order` | Java `/order/A17` | 普通、预售或 not_found | 不可见时终止后续查询 |
| `query_payment` | Java `/payment/A17` | paid、unpaid | 未付时停止 |
| `query_delivery` | Java `/delivery/A17` | sent、empty、timeout | 通信失败保留 unavailable |
| `search_rules` | 进程内 MCP 工具 | 适用规则和正文，或空证据 | 缺少证据不能推导时限 |

Agent 发出 `query_delivery({"order_id":"A17"})` 后，应用查表找到 `delivery`，用服务端绑定的用户取课堂凭据，拼接已校验的订单号。应用控制目标服务、路径、方法、超时与身份。禁止让模型提供完整 URL 或请求头。

## 给只读查询套一层适配器

`ToolRouter` 只需要满足调查代码用到的 `call_tool` 方法。缩小版用 HTTPX 处理一份固定回包。`MockTransport` 仅替代网络，路径和身份仍会经过断言。

```python [one_delivery.py]
import asyncio
import httpx

def java(request):
    assert request.url.path == "/delivery/A17"
    assert request.headers["Authorization"] == "Bearer demo-a"
    return httpx.Response(200, json={"order_id": "A17", "status": "empty"})

async def main():
    async with httpx.AsyncClient(base_url="http://business",
                                 transport=httpx.MockTransport(java)) as client:
        reply = await client.get("/delivery/A17",
                                 headers={"Authorization": "Bearer demo-a"})
        reply.raise_for_status()
        data = reply.json()
        if data["order_id"] != "A17" or data["status"] not in {"sent", "empty", "timeout"}:
            raise ValueError("无法核实发放证据")
        print(data["status"])

asyncio.run(main())
```

```text
empty
```

`sent` 也在允许的状态集合里。但如果收到的是 D20 的 `sent`，就不能拿来回答 A17。这里需要再核对订单号。

## 真实调用还多了哪些检查

<<< @/../examples/hybrid/bridge.py

读这段代码时沿 `delivery_mcp=None` 的默认路线走。`Order.model_validate` 拒绝多余字段和错误格式。`wire.inject` 注入当前调用的追踪上下文。HTTP 错误与解析失败统一抛出 `ReadFailure`，上层会停在 `unavailable`。`httpx` 的 3 秒配置限制各网络操作的等待，整次工具调用还受外层时间预算约束。

适配器将 Java JSON 放进 `CallToolResult.structured_content`，目的是复用同一套结果校验。这里实际发出的是普通 HTTP GET。第 19 章才会对照真正通过 MCP 发出的 `tools/call`。

::: details 展开最终校验 · 谁检查订单号、输出结构和允许的状态
<<< @/../examples/mcp_workshop/reader.py

`read` 拿到结果后复查订单号、字段与状态。`inspect_order` 再根据证据决定下一步。单独调用 `ToolRouter.call_tool` 得到原始结果时，最后一道检查还没运行。
:::

## 不要合并这三条路径

```text [相同问题的三条路径]
200 + empty    → 还要看规则和当前时点 → wait / review / presale …
200 + timeout  → 上游说自己无法确认   → unknown
HTTP 503       → 调用者没有可信响应   → unavailable
```

若把 503 降级成空列表，A17 在 10:20 就可能被错误地升级为人工工单。这里业务副作用比一个返回码更能说明区别。

::: details 什么时候才能重试？
确认调用为只读、剩余预算足够、故障可恢复，再由指定的一层发起有限重试。鉴权失败、响应串单或非法状态应立即停止。`timeout` 是成功响应中的业务状态，盲目重发请求未必能得到更可靠的证据。
:::

::: details 为什么不直接把 Java SDK 暴露给模型？
SDK 能做的事情通常多于该任务被授权做的事情。把少量已审定的操作暴露给图，既能单独限制参数与结果，也能记录到底使用了哪份证据。写操作保持在审批入口。
:::

## 两次都停在 unavailable，怎么知道哪一层出了问题

下表来自 `test_no_false_delivery`，发起的请求都是 A17。测试给订单、扣款提供正常结果，只换发放接口的回包。

| 返回内容 | 适配器 | 读取器与记录 |
|---|---|---|
| HTTP 200，D20、sent | 把 JSON 暂存到 `structured_content` | `read` 核对编号时抛出 `wrong_order` |
| HTTP 503，即使正文里也有 D20、sent | `raise_for_status()` 失败，抛出 `upstream_failure` | 未进入业务字段校验 |

`inspect_order` 先尝试读取，只有成功返回才写入 `facts`。两种情况的 `trace` 最后一步分别记下上面的失败原因，`facts` 都没有 `query_delivery`。Worker 保存的报告只保留订单、结论和事实，排查时要看详细执行记录才能分清哪一层拒绝。

以后接现有 RPC 服务，最先替换的是取回响应这一步。授权、订单号核对、状态白名单和失败原因仍然要保留。

**Python Agent 调用 Java 业务系统** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [HTTPX 超时](https://www.python-httpx.org/advanced/timeouts/) · [MCP 工具结果](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) · [Java MCP Server](./mcp-server)
