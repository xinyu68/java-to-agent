<script setup>
import McpLab from '../.vitepress/theme/McpLab.vue'
</script>

# MCP 整体架构

用户在一个编程助手里启用了两个服务，一个查发放记录，另一个读业务规则。当他提问“A17 要等多久”时，谁能看到完整问题？谁知道远端工具叫什么？谁最终决定是否允许读取这张订单？

## Host、Client 和 Server

| 角色 | 负责什么 | 这个案例中的例子 |
|---|---|---|
| Host，宿主应用 | 协调用户意图、模型、授权和客户端 | 编程助手或自建 Agent 应用 |
| Client，协议客户端 | 面向一个目标服务发现能力、发送调用、解析结果 | 发放客户端、规则客户端 |
| Server，能力提供方 | 暴露工具或资料，校验请求并执行 | 发放查询服务、规则服务 |

一个 Host 可以管理多个 Client。每个 Client 面向对应的 Server。Host 可以只把 `order_id` 交给发放客户端，再把商品类型交给规则客户端。后者通常用不到完整订单号或整段聊天记录。

## 为什么要在两处检查

下面用三个普通函数模拟职责。Host 的开关决定是否发出调用，Server 用当前身份可见的样本决定能否给出结果。Client 负责传递编号。三者都在同一个 Python 进程里，尚未发送 JSON-RPC 消息。

<<< @/../examples/mcp_labs/m03_architecture.py [mcp_labs/m03_architecture.py]

```text
Host 得到 disabled
Client 转发 A17
Server 收到 A17
Host 得到 empty
Client 转发 B01
Server 收到 B01
Host 得到 unavailable
```

第一行没有任何转发记录，表示 Host 提前停止。第二组成功到达 Server，发放查询返回空记录。第三组同样成功到达 Server，但当前样本里没有可见的 B01。**能连接服务和能访问某个订单是两种权限。**

## 对照一次 Java 服务调用

可以将 Host 类比为业务应用，Client 类比为它持有的服务代理，Server 类比为能力提供方。不过模型参与的应用还要决定应该把哪些工具展示给模型、哪些字段能够带回下一轮对话。一份服务返回的文本也不能自动获得调度另一个服务的权限。

新的 MCP 请求可以独立处理。客户端对象仍然可以复用进程或网络连接，Host 仍然可以保存[第六篇的任务检查点](../agent/checkpoint)。任务进度与一次协议请求有不同的生命周期。

## 在图上定位责任

点击下面的三个角色，先判断“停用工具”“请求发错服务”“订单不可见”分别应该从哪里开始排查。

<McpLab mode="architecture" />

::: details 自测 · Server 能看到用户完整的聊天历史吗？
它只能看到应用实际传来的内容和自己的数据。发放查询只需要已授权订单的编号时，就不要把完整对话当作参数发过去。
:::

::: details 面试追问 · 两个服务都有名为 search 的工具，Host 如何避免调用错服务？
Host 在注册时保留服务来源和远端工具名称。展示给模型时可以使用不同别名，执行时再映射到对应的 Client 与原始名称。不能让后加载的同名工具悄悄覆盖之前的工具。
:::

## 把一条问题拆成三份可观察记录

A17 的发放查询在客户端显示超时。模型供应商、宿主、MCP Server 和 Java 服务各自都有日志。若只按订单号查，同一笔订单的补查、用户重试和后台任务会混在一起。

```text [教学关联记录，时间相对同一请求开始]
  0 ms  host   trace=t5  model_call=c7  tool=query_delivery
 12 ms  client trace=t5  target=fulfilment  rpc_id=7
 18 ms  server trace=t5  upstream_request=u9  operation=delivery_read
```

`c7` 用于把结果回给模型，`7` 用于关联此次 JSON-RPC 往返，`u9` 能在业务日志中定位这次下游请求。`trace=t5` 是应用额外建立的关联关系，需要在边界处主动传递或记录映射。换一条连接后 JSON-RPC 编号可以再次出现，不能独自当成业务幂等键。

假如第三行完全没有出现，先核对 Host 是否批准、工具是否列出、请求有没有通过认证。若已有下游成功记录而宿主未收到结果，检查返回路径与剩余时限。不要把没有看到回包记录为业务未执行。

## 自己动手

在 PyCharm 中运行 `mcp_labs/m03_architecture.py`。把第三次调用改成 `host("B01", enabled=False)`，然后只看最后一组的日志。

::: details 展开参考解法与验收结果
预期只剩 Host 得到 disabled。若仍出现 Client 转发 B01，说明策略检查晚于发送动作。恢复开关后，Server 仍应保留自身的访问检查。
:::

**MCP 核心原理** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [MCP 架构概览](https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture) · [协议变更记录](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
