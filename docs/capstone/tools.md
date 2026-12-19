# 将业务查询能力封装为 MCP 工具

我们已经有 `ledger.rows`，为什么还需要 MCP？假设排查工作台与另一个调查客户端都要读取业务流水。把同一份 Python 函数复制到两个客户端，要分别维护参数格式、版本、异常和可见范围。用一个只读服务公布工具契约后，客户端可以发现工具并请求查询，服务端统一决定能查什么。

本章先使用本机回环地址，运行一次真实的 MCP 服务端和客户端。无需启动 Java，也不用提供模型密钥。后面再把同一个 `business` 工具的实现切换到 [Java 业务查询](./integration)。

## 对同一笔订单发三次请求

租户在服务创建时绑定为 `demo-a`。客户端提交的参数只有 `{"order":"REC-017","at":"10:05"}`。

| 工具 | `records` 的关键内容 | 可以得出的信息 |
|---|---|---|
| `account` | 一条 TX-10086 | 确认账户侧有扣减 |
| `business` | `[]` | 当前时刻业务查询成功，暂无可见流水 |
| `rules` | 一条 R02-v1 | 按本地快照状态适用 15 分钟宽限期 |

把查询时刻改成 10:12，第二个工具应返回 BZ-017。把订单换成另一个租户的 REC-099，服务返回工具错误。**成功查空和无权查询必须能被区分。**

## 输入契约要同时用于发现和执行

`reconcile/mcp_tools.py` 的 `Query` 约束订单格式和同日时刻。例如 `25:00`、`9:05` 或额外的 `tenant` 都会被拒绝。即使调用方手工拼出请求并跳过工具发现，执行前仍会触发同一份校验。

<<< @/../examples/reconcile/mcp_tools.py#contract

`Result` 沿用输入中的订单与时刻，又增加 `side` 和 `records`。这样客户端收到结果时可以核对它属于哪一次查询。单靠“返回了一个 JSON 对象”无法识别错配的回执。

## 服务端如何绑定课堂身份

先只读 `lookup` 函数的前三行。它使用创建服务时绑定的租户读取可见快照。两侧都没有可见记录时立即拒绝。只要账户侧存在，业务侧查空仍然是合法结果。

<<< @/../examples/reconcile/mcp_tools.py#server

`ToolAnnotations(read_only_hint=True)` 用来说明预期行为。真正的约束来自只注册三个读取函数和内部身份检查。此服务没有注册“改账”“重算余额”或“提交复核”，也不会把用户传入的字符串作为函数名动态导入。

`rules` 按本地快照计算状态再查可信目录，适合单独验证工具契约。完整调查图若遇到远端超时，则要用实际观察得到的 `unknown` 检索 R05。不能拿本地两侧正常时适用的条款覆盖远端故障。图中的 `search` 节点因此依据当次 `facts` 调用本地检索。

::: warning 课堂身份的适用范围
本例用固定租户、合成数据和临时本机端口。固定租户不能代替多用户身份认证。切换到真正的共享服务前，需要从受信任的认证上下文解析身份，把访问控制落到数据查询，限制可调用工具，并检查请求日志是否泄露敏感参数。
:::

## 客户端怎样判断能否采用结果

<<< @/../examples/reconcile/mcp_tools.py#client

`asyncio.timeout(5)` 包住一次 `call_tool`，不包含建立客户端连接的全部耗时。`reply.is_error` 为真说明工具未提供可用业务结果。成功时从 `structured_content` 读取结构化对象，再比对订单、查询时刻和数据来源。`records` 即便为空也原样返回。

这里用的是配套工程锁定的 MCP Python SDK。协议报文中的 `isError`、`structuredContent` 在该 SDK 的对象上分别用 `is_error`、`structured_content` 访问。排查字段名差异时，先区分抓到的协议 JSON 和程序正在处理的 Python 对象。

## 在 PyCharm 完整跑一遍

将下面的脚本放在配套工程根目录。`endpoint` 会在回环地址绑定一个空闲端口，等待服务启动，离开 `async with` 后关闭。两个请求沿用同一客户端连接。

```python [exercise_18.py]
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client
from mcp_workshop.local import endpoint
from reconcile import ledger, mcp_tools

async def demo(db):
    server = mcp_tools.make_server(db)
    async with endpoint(server) as url, Client(url) as client:
        tools = await client.list_tools()
        print(sorted(tool.name for tool in tools.tools))
        for at in ("10:05", "10:12"):
            rows = await mcp_tools.read(client, "business", "REC-017", at)
            print(at, [row["tx_id"] for row in rows])

with TemporaryDirectory() as folder:
    db = Path(folder) / "tools.db"
    ledger.seed(db)
    asyncio.run(demo(db))
```

```text [关键输出]
['account', 'business', 'rules']
10:05 []
10:12 ['BZ-017']
```

再运行 `tests/test_reconcile_agent.py` 中的 `test_mcp`。它还会把 `reader(url)` 传给真正的 `investigate`，验证调查图经 MCP 读取业务侧后得到 `matched`。因为调查入口是同步函数，测试用 `asyncio.to_thread` 让它在工作线程执行，主事件循环继续处理本机服务请求。如果把同步阻塞调用放回当前事件循环，可能出现客户端一直等待服务端处理的现象。

::: details 自测 · 工具报错时，为什么不能捕获所有异常后直接返回空列表？
空列表是一条成功的业务观察。直接返回它会把网络中断、权限拒绝或响应错配误写成“业务侧确认查空”。本例在适配器中把未获得可信业务回执转换成异常，由图标记未知。无权限的订单在图入口先做范围检查。
:::

::: details 动手题与参考解法 · 验证额外参数不会改变身份
在 `demo` 函数的客户端连接块里追加下列请求。这里直接调用 SDK，绕过练习中的 `read`，验证服务端自己的检查。

```python
bad = await client.call_tool("account", {
    "order": "REC-099", "at": "10:05", "tenant": "demo-b"
})
assert bad.is_error
hidden = await client.call_tool("account", {"order": "REC-099", "at": "10:05"})
assert hidden.is_error
```

第一次额外参数不符合契约，第二次参数格式合法但订单不可见。只测第一种无法证明数据层真的按租户隔离。
:::

延伸阅读 · [MCP 工具契约与结构化结果](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) · [用图编排这些读取动作](./graph)

**构建能够自主调查的 Agent · 18 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
