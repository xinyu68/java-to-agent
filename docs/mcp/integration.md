# MCP 服务分层与业务系统集成

公司已经有订单服务，返回 Java DTO 转成的 JSON。接入 MCP 时，最容易维护的切入点是把既有接口的业务含义翻译成一个稳定的工具契约。先明确哪一层持有订单事实，哪些字段才需要给模型。

## 沿着同一笔订单读三份契约

假设已有接口 `GET /orders/A17/delivery` 返回下面的合成数据。约定 PENDING 表示发放查询成功、暂未查到记录。本练习按这个约定映射，接入其他系统前必须核对真实业务定义。

```json
{"orderId":"A17","deliveryState":"PENDING","internalNote":"课堂样本"}
```

| 层次 | 负责什么 | 这次允许通过的字段 |
|---|---|---|
| 业务服务 | 维护订单事实和资源权限 | 返回原始业务 DTO |
| HTTP 适配器 | 处理 HTTP 状态与 DTO 校验 | order_id 和 state |
| MCP 工具 | 统一命名、状态与输出范围 | order_id 和 status |
| Agent | 组织后续动作 | 结合已授权证据判断是否要查条款 |

模型只提供订单号。下游目标地址、HTTP 方法、连接和超时配置由服务端固定。将任意 URL 当作工具参数会让调用者绕开这个业务边界。

## 本机模拟 Java 的 HTTP 接口

`orders` 是一个 FastAPI 应用，模拟 JSON 契约，不需要安装 JDK。`local_http` 是[传输实验](./http)的临时回环服务器。`adapter(http)` 把已经配置好的客户端绑定到工具函数。此处 MCP 客户端与工具在进程内直调，工具到订单服务这一跳使用真实 HTTP。

<<< @/../examples/mcp_labs/m17_integration.py [mcp_labs/m17_integration.py]

```text
{'order_id': 'A17', 'status': 'empty'}
{'order_id': 'D20', 'status': 'sent'}
{'order_id': 'T30', 'status': 'timeout'}
```

按一次调用顺序看关键细节。

1. 订单号先经过大写字母和两位数字的格式约束。适配器只拼接这个受限字段，服务地址来自应用配置。
2. `raise_for_status()` 让 HTTP 失败走异常路径。不要给连接失败的请求补一份状态为空的 DTO。
3. `Field(alias="deliveryState")` 将下游字段绑定为 state。`Literal` 将允许的业务状态写进解析契约，未知状态会触发验证失败。
4. 即使响应合法也要核对 `row.order_id`，防止把另一笔订单的结果交给当前任务。
5. 明确构造返回对象，忽略下游的 internalNote。它即使将来包含业务备注，也不会被这个输出字段列表直接传给模型。

## Java 团队怎样迁移已有能力

对于已有 Spring Boot 服务，可先从经过授权的只读 HTTP 接口接入，复用原本的鉴权和规则实现。如果业务主要通过 Dubbo 等 RPC 提供，可由现有 Java 服务或受控网关提供窄范围适配接口，继续在 Java 侧维护 DTO、错误分类与数据权限。不要为了模型读一份业务数据，再在 Python 中维护一个独立判定版本。

跨层传递请求标识时，区分 MCP 请求编号、应用的任务标识和下游的追踪标识。身份要来自经过验证的请求上下文，下游凭据单独管理。当前模拟服务只用于读固定教学记录，权限设计见[下一章](./auth)。

::: details 自测 · 为什么不直接返回 response.json()？
下游接口可能包含内部字段，也可能在不通知工具使用者时升级。显式选择字段并转换状态可以缩小暴露范围，减少上游对内部协议的依赖。
:::

::: details 面试追问 · Java 服务的 HTTP 状态码是 200，响应中写着 TIMEOUT，应该怎么处理？
200 说明 HTTP 这一次请求得到了成功响应。业务字段仍然要按契约解释。当前 TIMEOUT 只能转换成 timeout，不能把它视为空记录，更不能由此生成异常工单。
:::

## 对照两个例子的“不存在”分支

订单编号 `N00` 格式合法，却不存在。`mcp_labs/m17_integration.py` 的模拟 HTTP 服务用 `MISSING` 表示，适配器映射到 `not_found`。综合项目的读取顺序更严格，先核实订单存在且可见，再决定是否读取发放。两份代码不能只看工具名就直接互换。

| Java 响应或现象 | 契约适配 | 对上层的约束 |
|---|---|---|
| `orderId=D20, deliveryState=SENT` | 返回 `order_id=D20, status=sent` | 仍核对是否与发出请求的编号一致 |
| `deliveryState=TIMEOUT` | 生成 timeout | 不自动判为未发放 |
| `deliveryState=MISSING` | 教学适配器返回 not_found | 接入综合服务前需明确映射到不可见或读取失败 |
| 未知枚举 | DTO 校验失败 | 隔离新值并升级调用契约 |
| HTTP 请求本身未完成 | 无法构造可信结果 | 按传输错误处理 |

把下面这道题交给 Java 与 Python 两端各写一个测试。提交 A17 的查询，模拟响应却携带 D20 和合法状态 SENT。预期应为读取失败，模型看不到 D20 的正文。再给正确响应加入一个内部备注字段，输出仍只允许公开的订单号和状态。这样同时验证了关联与字段最小化。

## 自己动手

在 PyCharm 中运行 `mcp_labs/m17_integration.py`。将 D20 对应的 SENT 临时改成一个契约外的 DELAYED。调用后先查看 `result.is_error`，再观察结构化数据。

::: details 展开参考解法与验收结果
在打印前加 `print(code, result.is_error)`。D20 的校验应失败，不能得到伪造的 empty。当前示例的异常由 SDK 转成工具错误，业务系统还要将内部异常映射为经过脱敏的稳定错误。恢复 SENT 后重新运行。
:::

**MCP 企业级工程实践** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [Pydantic 字段别名](https://docs.pydantic.dev/latest/concepts/alias/) · [HTTPX 异步客户端](https://www.python-httpx.org/async/) · [HTTPX 超时设置](https://www.python-httpx.org/advanced/timeouts/) · [工具契约与错误](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
