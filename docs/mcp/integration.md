# MCP 服务分层与业务系统集成

公司已经有订单服务，返回 Java DTO 转成的 JSON。接入 MCP 时，最容易维护的切入点是把既有接口的业务含义翻译成一个稳定的工具契约。先明确哪一层持有订单事实，哪些字段才需要给模型。

## 沿着同一笔订单读三份契约

假设已有接口 `GET /orders/A17/delivery` 返回下面的合成数据。约定 PENDING 表示发放查询成功、暂未查到记录。示例按这个约定映射，接入其他系统前必须核对真实业务定义。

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
A17 {'order_id': 'A17', 'status': 'empty'}
D20 {'order_id': 'D20', 'status': 'sent'}
T30 {'order_id': 'T30', 'status': 'timeout'}
N00 工具不可用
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

::: details 为什么不直接返回 response.json()？
下游接口可能包含内部字段，也可能在不通知工具使用者时升级。显式选择字段并转换状态可以缩小暴露范围，减少上游对内部协议的依赖。
:::

::: details Java 服务的 HTTP 状态码是 200，响应中写着 TIMEOUT，应该怎么处理？
200 说明 HTTP 这一次请求得到了成功响应。业务字段仍然要按契约解释。当前 TIMEOUT 只能转换成 timeout，不能把它视为空记录，更不能由此生成异常工单。
:::

## 对照两个例子的“不存在”分支

`N00` 通过了格式校验。模拟 Java 服务返回 `MISSING`，它能说明目标记录不存在，却不是一次成功的发放查询。订单查询可以返回 `not_found`。发放工具只接受 `sent`、`empty`、`timeout`，因此必须在适配边界停止。

| 下游实际返回 | 适配器处理 | 读取器能交给图的事实 |
|---|---|---|
| D20，SENT，附带内部备注 | 只构造订单号和 sent | sent |
| T30，TIMEOUT | 返回明确的下游业务状态 | timeout |
| N00，MISSING | 抛出可公开的 ToolError | 无，读取器报告 tool_error |
| 未约定的枚举或请求 A17 却返回 D20 | 校验失败，工具不可用 | 无 |
| 下游 HTTP 503 | 适配器无法取得可信记录，工具不可用 | 无 |

## 怎样确认错误没有写进 Agent？

`make_observer` 会返回一个读取函数。读取成功时，函数交回一份包含新事实的更新，交给图合并。读取失败时，函数抛出 `ReadFailure`，图拿不到这份更新。判断成功要看返回值，只检查原来的 `state` 会漏掉这个区别。

下面用两个初始事实都为空的订单做对照。`ASGITransport` 把 HTTP 请求直接交给进程内的 FastAPI 应用，不需要另外启动服务。示例使用[配套工程](../reference#mcp)中的模块，可在工程根目录运行。

```python [mcp_delivery_observation.py · 可选的独立脚本]
import asyncio

import httpx
from mcp import Client
from mcp_labs.m17_integration import adapter, orders
from mcp_workshop.reader import ReadFailure, make_observer


async def verify():
    transport = httpx.ASGITransport(app=orders)
    async with httpx.AsyncClient(transport=transport, base_url="http://local") as http:
        async with Client(adapter(http)) as client:
            observe = make_observer("alice", {"query_delivery": client})
            for order in ["D20", "N00"]:
                state = {"owner": "alice", "order": order,
                         "action": "query_delivery", "facts": {}}
                try:
                    update = await observe(state)
                except ReadFailure as error:
                    print(order, error, state["facts"])
                else:
                    print(order, update["facts"])


asyncio.run(verify())
```

```text
D20 {'query_delivery': 'sent'}
N00 tool_error {}
```

`else` 只在 `try` 正常结束时执行，所以第一行打印新事实。第二行进入 `except`，显示错误和仍为空的原始事实。此时把 `tool_error` 填成 `empty` 就会误导后面的订单判定。`tests/test_mcp_contract.py` 的 `test_business_boundary` 还核对成功响应只有两个字段，且文本块中没有 `internalNote`。

**MCP 企业级工程实践** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [Pydantic 字段别名](https://docs.pydantic.dev/latest/concepts/alias/) · [HTTPX 异步客户端](https://www.python-httpx.org/async/) · [HTTPX 超时设置](https://www.python-httpx.org/advanced/timeouts/) · [工具契约与错误](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
