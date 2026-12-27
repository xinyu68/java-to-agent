# 工具发现与完整调用链

现在让一个 Python 进程当客户端，另一个进程运行服务。客户端只知道工具名和参数约定，不会直接调用服务器函数。我们用四个订单验证一次真正的跨进程调用，依然不接入大模型。

## 同一个文件为什么会执行两次

1. 在 PyCharm 右键运行，程序没有 `--serve` 参数，进入客户端入口。
2. `StdioServerParameters` 指定用当前解释器启动同一脚本，并加上 `--serve`。子进程因此只运行服务端入口。
3. 父进程进入 `async with Client(params, ...)`，SDK 负责启动子进程和管理通信。列出工具后，父进程依次发出四次调用。
4. 父进程读取响应并打印状态，离开上下文时由 SDK 清理通信资源。

课堂服务只登记一个工具，因此只读一页。面向未知服务时应复用[上一章的分页方式](./client)。真实项目里服务与客户端也可以分别放在两个工程，各自维护自己的依赖。

## 先检查工具错误，再读结构化数据

下例用临时客户端连接实际的 stdio 服务。读超时设置为 10 秒。T30 在服务内部直接返回合成的业务超时标记，不会故意让客户端等待 10 秒。

<<< @/../examples/mcp_labs/m12_calling.py [mcp_labs/m12_calling.py]

```text
发现 ['query_delivery']
A17 empty
D20 sent
T30 timeout
B01 不可用
```

父进程负责 `list_tools` 和 `checked_status`，子进程负责执行 `query_delivery`。客户端核对的是被传回的对象。若要区分“根本没收到调用”和“收到却返回错误”，可以通过[标准流与日志](./stdio)观察服务端。

## 逐条验收结果

| 输入 | 看到什么 | 客户端可以继续做什么 |
|---|---|---|
| A17 | empty | 核对宽限期和商品类型 |
| D20 | sent | 报告已经找到发放记录 |
| T30 | timeout | 保持状态未知，按策略重查 |
| B01 | 工具失败 | 停止，不用其他身份绕过限制 |

程序还会核对结果中的订单编号。JSON-RPC 的请求 id 能关联一次响应，却无法判断某个业务适配器是否误把 D20 的缓存数据返回给 A17。像检查 RPC 返回 DTO 一样，应用仍需要核对关键业务字段。

在这个脚本里，B01 是唯一预设的拒绝样本。面对其他服务，`is_error` 还可能表示参数校验或业务执行失败。不要仅凭这个布尔值就对所有失败作出权限判断。

## 如果迟迟没有输出

确认 PyCharm 的运行参数为空。手动设置 `--serve` 会让当前进程只等待客户端输入。也不要去掉给子进程传递的标志，否则它可能再次创建客户端。调试输出应留在父进程，服务端的标准输出要给协议使用。

::: details 两端都写在一个文件中，能证明真的分进程了吗？
关键是 Client 收到的是子进程启动参数，而非 server 对象。可以分别在父进程日志和服务端标准错误记录进程号，二者应不同。进程号随运行变化。
:::

::: details 工具列表昨天有这个名字，今天没有，应该先查什么？
先确认目标服务和当前授权，再检查能力、分页与工具版本。必要时刷新清单。缺少预期工具就停止该步骤，不应自动调用另一个来源的相似工具。
:::

## 用同一批输入核对调用契约

Client 已经拿到了服务返回的结构化对象。下一步要分别核对订单号和状态值。本次发出的请求是 `query_delivery(A17)`。

| 回包摘录 | 格式检查 | 下一步 |
|---|---|---|
| `A17, empty` | 通过 | 继续核对支付与规则 |
| `D20, sent` | 两字段类型都对 | 订单不一致，停止使用 |
| `A17, delayed` | 是字符串 | 当前调用方不认识该状态，保留未知 |
| 只有一段文字“发放成功” | 缺少本例承诺的结构化内容 | 记录响应不符合契约，不凭措辞推进 |

这些情况对应不同层次。本例的 `checked_status` 核对结构、订单号和发放状态。综合项目的 `mcp_workshop/reader.py` 用工具名查找 `VALUES`，同样的状态值必须属于当前工具的值域。把支付的 paid 误发给发放工具，也要拒绝。

::: details 如果目录先列出了工具，稍后调用失败怎么办？
对照[目录刷新](./discovery)，先判断权限或可用性是否改变。必要时刷新一轮目录，原请求仍要按失败处理。目录里又出现同名工具，也不能跳过授权与契约兼容检查。
:::

## 同一笔 A17，为什么 paid 也会被拒绝？

```python
from mcp_labs.m12_calling import checked_status

for order, status in [("A17", "paid"), ("A17", "sent"), ("D20", "sent")]:
    try:
        print(checked_status("A17", {"order_id": order, "status": status}))
    except ValueError as error:
        print(error)
```

```text
发放状态无效
sent
订单号不匹配
```

这三份是假设的回包副本。第一份混进了支付状态。第二份通过检查，只表示字段符合发放契约。第三份即使说的是已发放，也无法回答 A17 的问题。

**Resources、Prompts 与 MCP Client** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [Python Client](https://py.sdk.modelcontextprotocol.io/client/) · [stdio 传输](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio) · [工具协议](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
