# 开发自己的 MCP Client

前几章通过 `Client(server)` 调用了一次工具。接入真正的工具服务时，还要考虑服务标识、能力支持、工具分页以及客户端何时关闭。这里把发现逻辑提成一个可以接收不同 Client 的函数。

## 发现分成两步

第一步看服务支持哪些能力。客户端进入异步上下文后，可读取 `server_info`、`protocol_version` 和 `server_capabilities`。若没有 tools 能力，应用还可以继续使用该服务的资源或提示词，无须硬发一次工具请求。

第二步获取实际可用的工具。声明支持 tools，不代表列表必定有内容，也不保证目标名称一定在第一页。Java 的游标分页经常要求把服务端返回的下一页标记原样传回，本例遵循相同思路。

## 从第一页读到最后一页

`cursor=None` 请求第一页。取到结果后累计名字，若有下一页就把 `next_cursor` 交回去。不要把这个值当整数自行加一。示例仅注册一个工具，默认只经过一页。

<<< @/../examples/mcp_labs/m11_client.py [mcp_labs/m11_client.py]

```text
delivery 2026-07-28
['query_delivery']
```

第一行输出服务名和这次连接采用的协议版本，第二行是具体工具名。这次使用的是进程内客户端，不经过操作系统管道。你可以先在本页检查能力发现，再到[下一章](./calling)换成真实子进程。

## 为什么把生命周期放在调用者手里

`tool_names` 只借用已打开的 Client，不负责关闭它。同一个使用方还可能继续调用工具、读取规则。让最外层的 `async with` 统一管理，可以避免拿到工具列表后连接已经被提前关闭。

## 接入更多服务前的两个检查

- 工具清单很大时，要给分页设置总超时或页数上限。若服务异常地反复给出同一个游标，应明确报错，不能陷入死循环。
- 持有多个服务的工具清单时，用服务来源和工具名共同定位远端目标。授权环境变化后，重新核对列表，避免把其他调用者的清单直接拿来用。

::: details 若第一页只有两个工具，能否据此认定已经读完？
不能根据数量推断。用返回的 next_cursor 判断是否还需继续查询。SDK 已把协议的 nextCursor 映射到该属性。
:::

::: details 能力声明和工具清单分别解决什么？
能力声明说明能否调用这类方法。工具清单才给出具体名称、说明与参数结构。真实调用还要通过服务端授权与输入校验。
:::

## 当第二页永远请求不完

首屏工具列表为空，能不能马上返回？下面这个服务把发放工具放在第二页。我们用 `AsyncMock` 依次返回两个对象，真实的 `tool_names` 仍按协议字段去读。第二次回放里，服务器反复要求读取 p2。

```python
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from mcp_labs.m11_client import tool_names

async def example(last):
    client = SimpleNamespace(
        server_capabilities=SimpleNamespace(tools=object()),
        list_tools=AsyncMock(side_effect=[
            SimpleNamespace(tools=[], next_cursor="p2"),
            SimpleNamespace(tools=[SimpleNamespace(name="query_delivery")], next_cursor=last),
        ]),
    )
    try:
        print(await tool_names(client))
    except ValueError as error:
        print(error)
    print("请求次数", client.list_tools.await_count)

asyncio.run(example(None))
asyncio.run(example("p2"))
```

```text
['query_delivery']
请求次数 2
游标重复或页数超限
请求次数 2
```

两次都访问了首页和 p2。第一组读到 `None` 才交付列表。第二组虽然已经见到发放工具，下一次循环会发现 p2 用过，在第三个请求发出前拒绝整份目录。32 页是示例的保护上限，实际部署还要限制发现总时长。

`mcp_workshop/reader.py` 中的 `discover` 遵守同样的结束条件，只保留事先审核的工具。中途网络失败也不会返回半份名单。旧目录如何更新见[动态发现](./discovery)。

## 每一页都合法，合起来仍可能有问题

开始列举时有两个工具，第一页是订单，第二页是发放。读到第一页后管理员撤掉发放查询，再加入回执查询。握在手里的旧游标可能返回旧结果，也可能报错。游标是服务端提供的不透明值，客户端不要自己给它加一或猜测含义。

这个问题和“同一游标重复出现”不同。即使只发了两次请求，拿到的目录也可能已经过期。下面进入[动态发现的双页实验](./discovery)，把通知安排在第二次请求和第二次响应之间。

**Resources、Prompts 与 MCP Client** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [Python Client](https://py.sdk.modelcontextprotocol.io/client/) · [SDK 分页](https://py.sdk.modelcontextprotocol.io/advanced/pagination/) · [SDK 迁移指南](https://py.sdk.modelcontextprotocol.io/migration/)
