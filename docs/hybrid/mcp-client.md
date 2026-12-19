# Python Agent 接入 Java MCP Server

在 [HTTP 适配器](./adapter)里，Python 知道 Java 的 URL 和 JSON 字段。换成 MCP 后，Python 先问服务端有哪些工具，再按公开的输入结构发送请求。这一次要验证三件事，分别是**能发现工具、能解释响应、能在真实调查中替换一个读取动作**。

## 先看端口，避免多起一个服务

| 端口 | 进程 | 这一章中的职责 |
|---|---|---|
| 8021 | JDK 8，`BusinessApplication` | 校验课堂身份并查订单、支付、发放 |
| 8022 | JDK 21，`AiApplication` | 在 `/mcp` 暴露只读工具，把查询交给 8021 |
| 无监听端口 | Python，`verify_hybrid_mcp.py` | 作为 MCP 客户端，驱动两单 LangGraph 调查 |

本实验可以不启动 8020。Java MCP Server 固定使用教学用户 Alice，所以只能检验**单一身份**的调用。多用户主线仍使用每次请求绑定身份的 REST 适配器。

## 在脑中发送一次请求

Python 使用 `mcp==2.4.0`，Java 使用本篇锁定的 Spring AI 版本。`mode="legacy"` 指定使用 `initialize` 握手，传输仍然是 Streamable HTTP。服务端地址是 `http://127.0.0.1:8022/mcp`，不需要改成旧式 SSE 地址。

```text [省略协议编号和通知以外的细节]
客户端 → 服务端    initialize
服务端 → 客户端    选择可共同使用的协议版本，声明工具能力
客户端 → 服务端    notifications/initialized
客户端 → 服务端    tools/list
服务端 → 客户端    query_delivery，参数 order_id 为字符串
客户端 → 服务端    tools/call，order_id = A17
服务端 → 客户端    工具结果，文本中包含 JSON
```

下面是一次调用的核心数据。外层的 `id` 用来匹配 RPC 请求，订单号要在业务结果中另行核实。

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"query_delivery","arguments":{"order_id":"A17"}}}
```

本例客户端从 `content[0].text` 读到 `{"order_id":"A17","status":"empty"}`。即使它看起来像一个对象，SDK 暴露出来的仍然是字符串。先检查 `is_error` 和内容类型，再解析 JSON、验证订单号和状态。遇到返回 `structuredContent` 的另一种服务时，应按其声明的结构选择解析路径。

## 让调查图真正使用 Java MCP

<<< @/../examples/verify_hybrid_mcp.py

`async with` 帮忙管理连接。先检查 `list_tools()` 的输入字段，随后分别查询四笔订单，最后把同一个连接注入 `routed`。`build` 的图结构没有变化，只有 `query_delivery` 改走 8022。订单和支付仍读 8021，规则仍在 Python 检索。

```text [两套 Java 服务就绪时的输出]
query_delivery ['order_id']
A17 empty
D20 sent
T30 timeout
B01 not_found
LangGraph + Java MCP review unknown
```

A17 的 `empty` 还要结合扣款成功与 A1 规则，20 分钟时才判为 `review`。T30 返回 `timeout`，证据到此为止。B01 属于 Bob，Alice 直接查发放时，Java MCP 包装层将不可见响应映射为 `not_found`。完整调查会先查询订单可见性，通常走不到发放这一步。

## 联调失败时只查第一处差异

| 现象 | 优先核实 |
|---|---|
| 连接被拒绝 | 8022 对应进程是否已启动，是否误填了第七篇的 8765 |
| 服务可达但没有目标工具 | 查看注册的 ToolCallbackProvider 和 `tools/list`，不要猜工具名 |
| 能发现但调用失败 | 确认 8021 已就绪，字段是 `order_id`，实例可访问合成订单 |
| 返回 200 却提取不到状态 | 分开看协议错误、工具错误、内容类型、内层 JSON |
| 单工具成功、整图失败 | 检查调用身份、订单号关联、规则证据和结果白名单 |

::: details 自测 · MCP 地址能在浏览器打开才算正常吗？
普通浏览器 GET 无法替代会话初始化、内容协商和工具调用。用真正的客户端依次完成发现和调用。单个 HTTP 状态码不能证明业务查询已成功。
:::

::: details 面试追问 · 如果 Java 与 Python SDK 的协议版本不匹配呢？
先对照双方支持的协议、传输和握手，在依赖升级检查中运行最小互通用例。无法协商时应中止该连接。若另有经验证的 HTTP 适配器，可由运维显式切回，并重新检查身份和状态语义。
:::

## 自己动手

在 IDEA 中分别用两个 SDK 运行两个主类。在 PyCharm 运行上面的文件，复制一份，将最后的 `minute=20` 改为 `minute=15`，先保持断言不动。

::: details 参考解法与验收
四次直查仍通过。最后的状态断言应失败，因为 A1 规定超过 15 分钟才进入复核。把预期改成 `["wait", "unknown"]`，输出应为 `LangGraph + Java MCP wait unknown`。若你发现 T30 也随着时钟变化，检查是否把业务未知错误地转成了查空。
:::

**Python Agent 调用 Java 业务系统** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [MCP 传输规范](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports) · [工具发现与结果格式](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) · [工具权限](./security)
