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

::: details 自测 · 若第一页只有两个工具，能否据此认定已经读完？
不能根据数量推断。用返回的 next_cursor 判断是否还需继续查询。SDK 已把协议的 nextCursor 映射到该属性。
:::

::: details 面试追问 · 能力声明和工具清单分别解决什么？
能力声明说明能否调用这类方法。工具清单才给出具体名称、说明与参数结构。真实调用还要通过服务端授权与输入校验。
:::

## 当第二页永远请求不完

假设服务端给出三页响应，返回的下一页游标依次是 `p2`、`p3`、`p2`。前文的最小循环只检查 None，遇到这种异常会继续重复请求。实际调用方需要在预算内停止，避免无限占用连接或模型动作。

```python [可独立运行 · 手工模拟服务端游标]
pages = {None: "p2", "p2": "p3", "p3": "p2"}
seen = set()
cursor = None
while True:
    if cursor in seen or len(seen) >= 32:
        print("目录无效", len(seen))
        break
    seen.add(cursor)
    cursor = pages[cursor]
    if cursor is None:
        print("目录完整")
        break
```

输出 `目录无效 3`。把 p3 对应的值换成 None，输出 `目录完整`。32 是课堂程序自定的页数上限。游标由服务器产生，客户端原样回传，不尝试自行递增。还应给整轮发现设置总时限，避免每页都刚好慢于预期。

在 `mcp_workshop/reader.py` 中对照 `discover`。它先检查循环和页数，再把已审核工具纳入集合。若第二页失败，不发布这轮半成品。下一步要决定何时放弃旧目录，见[动态发现](./discovery)。

## 自己动手

在 PyCharm 中运行 `mcp_labs/m11_client.py`。在 `main` 定义之前注册第二个无参只读工具，然后对名字列表排序再打印。

::: details 展开参考解法与验收结果
增加装饰器 `@server.tool()`，下一行写 `def service_version() -> str:`，函数体返回 `"demo"`。改用 `print(sorted(await tool_names(client)))`，预期为 `["query_delivery", "service_version"]` 两个名称。排序能让断言与注册顺序无关。
:::

**Resources、Prompts 与 MCP Client** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [Python Client](https://py.sdk.modelcontextprotocol.io/client/) · [SDK 分页](https://py.sdk.modelcontextprotocol.io/advanced/pagination/) · [SDK 迁移指南](https://py.sdk.modelcontextprotocol.io/migration/)
