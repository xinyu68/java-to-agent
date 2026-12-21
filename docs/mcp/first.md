# 创建第一个 MCP Server

这一章的目标是亲眼看到工具名，再调用一次。需要安装官方 Python 包 `mcp`，不需要大模型、端口或线上账号。例子锁定 Python 3.12 和 **MCP Python SDK 2.4.0**。

## 在 PyCharm 做好准备

1. 用 [PyCharm](../basics/pycharm) 打开[新版工程](../reference#mcp)的根目录，确认项目解释器是 Python 3.12。也可以自行新建空项目，在 Python Packages 中搜索 `mcp`，核对官方项目与版本，安装 2.4.0。
2. 新建 `delivery_lab.py` 并复制完整代码。文件不要命名为 `mcp.py`，否则 Python 可能优先从本地文件解析同名模块，出现循环导入或找不到子模块。
3. 右键运行文件。第一次练习采用进程内客户端，同一次运行就会完成工具登记、查询和退出。

## 注册和执行分别在什么时候发生

`MCPServer("delivery")` 创建服务对象。Python 加载模块时，`@server.tool()` 登记下面的函数。登记时只读取函数定义，发放查询要等 `call_tool` 才执行。这个时序与 Spring 在启动时注册 Controller、请求到来后再调用方法相似。

<<< @/../examples/mcp_labs/m05_first.py [mcp_labs/m05_first.py]

```text
['query_delivery']
{'order_id': 'A17', 'status': 'empty'}
```

第一行来自 `list_tools()` 的工具清单，第二行来自一次实际函数执行。`structured_content` 是应用可以直接读取的结构化结果。`async with` 管理客户端进入与退出，`asyncio.run(main())` 给这段异步流程提供事件循环。

## 为什么程序会自己结束

这里的 `Client(server)` 默认走进程内直调，适合测试工具逻辑。它没有发送完整的 JSON-RPC 网络报文，也没有在后台留下常驻服务。若要由外部客户端启动服务，可以把文件末尾从 `if __name__` 开始的两行一起替换成下面的代码。

```python
if __name__ == "__main__":
    server.run(transport="stdio")
```

这种入口等待标准输入，手动运行时没有立即打印结果是正常的。不要同时保留两个入口，也不要往服务端标准输出加调试文字。[完整调用链](./calling)会从另一个进程启动它。

## 对照旧教程

官方 SDK v1 常见 `from mcp.server.fastmcp import FastMCP`，本篇 v2 入口是 `from mcp.server import MCPServer`。独立发行的 `fastmcp` 包有自己的版本和文档，不能单凭类名替换依赖。

::: details 自测 · 直接执行 query_delivery("A17") 有什么验证缺口？
只能说明这个函数返回预期结果。工具是否注册、名称是否正确、客户端能否获取结构化输出，都要通过客户端确认。
:::

::: details 面试追问 · 为什么还要做子进程或 HTTP 测试？
进程内调用绕过外部传输。它发现不了解释器路径错误、标准输出混入日志、网络断连和 HTTP 认证错误。
:::

## 明确三种“已经启动”的区别

| 运行到哪里 | 现在实际具备什么能力 | 哪个测试能证明 |
|---|---|---|
| Python 导入模块、执行装饰器 | 当前对象知道函数及其输入说明 | 直接检查工具列表 |
| 打开 `Client(server)` 的上下文 | SDK 内存通道可往返 | 发一次 tools/call 并核对结构化结果 |
| 启动 stdio 或回环 HTTP 入口 | 其他进程能按约定传输访问 | 独立客户端实际连接并发起同一查询 |

在 PyCharm 给工具函数的第一行打断点。先只执行列举，再执行调用。列举通常读取注册信息，不应进入真实的订单读取逻辑。若列举阶段就打开了数据库或执行了网络请求，检查是否把初始化动作写在模块顶层。导入模块时的副作用会让每个测试进程重复执行这些操作。

第一个实验选内存通道，快速确认接口契约。之后用[子进程](./stdio)检查解释器和输出流，用[回环 HTTP](./http)检查地址与请求头。

## 自己动手

在 PyCharm 中运行 `mcp_labs/m05_first.py`。把调用参数从 A17 换成 D20，观察工具名与结果。再在个人练习副本中去掉 `@server.tool()`，暂时只运行列表查询。

::: details 展开参考解法与验收结果
第一次工具名仍为 query_delivery，D20 的 status 应为 sent。第二次保留函数却移除注册后，列表中不再有该工具。恢复装饰器再做调用。
:::

**从零开发 MCP Server** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [Python SDK 入门](https://py.sdk.modelcontextprotocol.io/) · [SDK v2 新特性](https://py.sdk.modelcontextprotocol.io/whats-new/) · [进程内测试](https://py.sdk.modelcontextprotocol.io/get-started/testing/)
