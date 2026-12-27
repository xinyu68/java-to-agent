# LangChain 集成 MCP

[第十二章](./calling)里，Python 客户端已经能查到 A17 的发放状态。现在希望[第六篇的 LangChain Agent](../agent/langchain)也能使用它。先从一个问题入手：服务端提供了四个工具，当前 Agent 只负责查询发放，应该把几个工具交给模型？

只选 `query_delivery`。服务发现给出了候选能力，应用还要根据任务缩小范围。本章先用 LangChain 的标准工具接口做一次转换，再看官方适配器能省掉哪些步骤。

## 从两个接口中找出对应关系

| MCP 侧 | LangChain 侧 | 适配时做什么 |
|---|---|---|
| `tools/list` | 可用的工具对象 | 核对工具名并应用白名单 |
| `inputSchema` | `args_schema` | 用本地审核过的 Order 约束输入 |
| `tools/call` | `tool.ainvoke` | 等待远端执行，限制单次耗时 |
| `structuredContent` | 工具返回值 | 核对返回订单号、状态，再交给模型 |
| `isError` | 调用失败 | 保留错误类型，禁止转换成查空 |

在 Java 里，调用方通常依赖一个接口，底层可以换成 RPC 代理。这里也保留一个单一职责的入口。不同点在于工具名、描述和参数定义还会影响模型的选择，因此不能把任意新发现的描述原样并入高权限上下文。

## 路线一 · 用一个函数限制工具的能力

先看这个函数的输入和输出。它接收一条可用的连接，返回一个能被 LangChain 调用的工具对象。`endpoint` 在本机选取空闲端口，`Client(url)` 负责真实的 Streamable HTTP 通信。`discover` 遍历分页，只保留本项目允许的名称。`Order` 只接收一位大写英文字母加两位数字组成的订单号，其他字段直接拒绝。

<<< @/../examples/mcp_labs/m21_langchain.py#adapter [m21_langchain.py · 只提供查询]

`lookup` 里能取到外层的 `client`。调用方只能提供 `order_id`。若入口还传了 `bound_order="T30"`，模型即使填入格式正确的 A17，也会在发出请求前被拒绝。下面是完整程序的输出。

```text
query_delivery A17 empty
query_delivery T30 timeout
['query_delivery'] d7 timeout 未发放 → 拦截
['query_delivery'] d7 timeout 状态未知 → 状态未知
```

沿着第一行倒推。`ainvoke` 收到 `{"order_id":"A17"}`，先做参数校验，再等待 `lookup`，最后由 `read` 发送请求。服务端返回同一个订单的 `empty`，含义是查询成功但没有记录。第二行也成功完成了 MCP 通信，发放系统返回的业务状态却是 `timeout`。

`lookup` 捕获了已连接的 client。把这个工具保存到全局、等客户端关闭后再调用，会用到失效的连接。接入 `create_agent` 时把工具放入列表，完整的异步调用也要安排在客户端的有效期内。

## 同一条工具回执，为什么两个回答只有一个能通过

前两行直接调用工具。后两行各走一遍 `create_agent`。为了固定模型的选择，示例回放两条模型消息，工具则真的通过本机 HTTP 调用。以第三行为例，每次会话只有四条消息。

| 顺序 | 谁发的 | 本次内容 | 应用怎样处理 |
|---|---|---|---|
| 1 | 用户 | T30 发放了吗 | 入口绑定本次订单 T30 |
| 2 | 模型 | 选择唯一可用的查询工具，请求编号 d7 | 先核对参数，再调用一次 MCP |
| 3 | 工具 | `ToolMessage` 带回 d7 和 timeout | 核对请求编号、工具名、执行状态和业务值 |
| 4 | 模型 | 未发放 | 超时无法证明未发放，拦截回答 |

第四行的第二次会话只换了最后一句，回执支持“状态未知”。两次会话彼此独立，所以脚本可以使用同一个演示编号。这里限制为一次工具调用和三句固定话术，适合展示证据核对。允许多轮调用时，要按每个请求的编号分别配对。

::: details 展开回放、工具调用与结果检查

<<< @/../examples/mcp_labs/m21_langchain.py [mcp_labs/m21_langchain.py]

:::

::: details 展开适配层，逐行核对如何识别错误
<<< @/../examples/mcp_workshop/reader.py [mcp_workshop/reader.py]
:::

## 路线二：使用 LangChain 的 MCPAdapter

本项目的 LangChain 1.7.0 提供 `langchain.mcp`，导入时会提示 Beta。它使用独立的 FastMCP 库处理客户端连接。官方 Python SDK 和这个适配器分开安装，方便判断问题发生在哪层。

下面的程序列出所有工具，只调用其中一个。想在 PyCharm 复现时，选用同一解释器并额外安装 `adapter/requirements.txt`。默认示例和整套单元测试都不依赖这个选修包。

<<< @/../examples/try_mcp_adapter.py [try_mcp_adapter.py]

```text
['query_delivery', 'query_order', 'query_payment', 'search_rules']
text {"order_id":"A17","status":"empty"}
```

这里展示当前锁定版本第一块内容的类型和文本，省略了随机生成的块编号和 Beta 提示。第一条路线输出一个经过业务校验的状态值。第二条路线输出内容块。不能假定所有工具都有文本首块，图片、资源或错误结果需要按实际类型处理。

## 什么时候值得保留手写适配器

如果只需快速发现和接入一组内部工具，适配器能减少重复代码。如果下游判定依赖严格的状态枚举、调用方还需要比对返回订单，建议把这些约束保留在自己的适配层。更换依赖后，用相同的 A17、T30、B01 重跑契约测试。

::: details MCP 工具名相同，就能无条件替换吗？
不能。两端还要约定参数范围、返回结构和状态语义。尤其要确认“查空”和“无法判断”不会被映射成同一个值。
:::

::: details 为什么明明有动态发现，还要保留本地模型？
动态发现解决“服务现在提供什么”。本地模型约束“这版应用能安全处理什么”。当服务更新引入新字段或状态，应该先暴露契约变化，再决定升级还是兼容。
:::

## 把多个服务的工具交给模型之前

假设履约和支付都提供一个叫 `lookup` 的工具。直接按名字放入字典会让后加入的实现覆盖前一个。模型输出里也只有一个 lookup，事后无法知道原来打算查谁。

在宿主中建立受控别名表。下面只演算映射，不发出真实请求。别名来自适配配置，发送到 MCP 的仍是原始名称。

```python
approved = {
    "delivery_lookup": ("fulfilment", "lookup"),
    "payment_lookup": ("payments", "lookup"),
}
for selected in ("delivery_lookup", "lookup", "payment_lookup"):
    print(selected, approved.get(selected))
```

```text
delivery_lookup ('fulfilment', 'lookup')
lookup None
payment_lookup ('payments', 'lookup')
```

中间一行没有命中已批准的别名，宿主应拒绝。真正包装时，StructuredTool 的 name 使用受控别名，函数闭包固定当前服务与原始工具名。确认参数、结果格式与授权上下文符合约定后才把它加入候选。不要从模型参数中解析目标地址。

::: details 实验 · 刷新后，模型手里的旧别名还可以调用吗？
别名可能被撤销，也可能重新指向不同契约。执行时用当前有效的映射和权限重新核对。如果服务只增加了一个同名工具，先把它隔离到待确认清单，不能覆盖已经审核的路由。本篇[综合服务](./workshop)对未经配置的重名能力选择停止组装。
:::

## 三种拦截发生在不同位置

服务只剩 `query_order` 时，工具还没创建就报 `LookupError`。工具存在但请求多带 `owner` 时，`Order` 拒绝额外字段。这两种情形都没有业务读取。第三行回放已经查过一次 T30，最后被挡住的是模型的错误结论。只看一句“失败”，很容易把三种情况混在一起。

**Agent 集成与综合实战** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [LangChain MCP 集成](https://docs.langchain.com/oss/python/langchain/mcp) · [LangChain 工具](https://docs.langchain.com/oss/python/langchain/tools) · [MCP 工具契约](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
