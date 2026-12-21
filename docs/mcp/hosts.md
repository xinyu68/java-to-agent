# Codex 等 AI 客户端接入与版本兼容

上一章已经确认服务能独立工作。接入 Codex 这类宿主后，还要检查它连接的服务实例、允许提供给模型的工具，以及当前请求究竟有没有发生调用。本章的默认脚本只在内存中读取示例 TOML，不会打开或修改任何实际客户端配置。

## 用一个只读工具做最小接入

如果希望用本地 Codex 客户端尝试，先在 PyCharm 运行 `main_mcp.py`，确认[固定的 HTTP 入口](./inspector)可以读取合成订单。同一台电脑上的客户端可连接 `http://127.0.0.1:8765/mcp`。远程运行的宿主访问自己的回环地址，无法由此访问你电脑上的进程。

在支持 MCP 的本地桌面客户端，找到 Settings → MCP servers → Add server，选择 Streamable HTTP，输入服务名 `delivery_lab` 和本机地址，保存并按界面提示重新启动连接。若使用项目范围的配置，可在**可信练习项目**的 `.codex/config.toml` 中加入以下独立段落。两个入口选其一，已有同名段落时先核对，避免重复定义。

```toml
[mcp_servers.delivery_lab]
url = "http://127.0.0.1:8765/mcp"
enabled_tools = ["query_delivery"]
```

`delivery_lab` 是宿主内的服务标识，`query_delivery` 是服务暴露的实际工具名。显式允许列表将本次实验限制到发放查询。如果界面只配置了 URL，还需要在宿主中检查实际启用的工具范围。不要将业务凭据粘贴到练习项目。

## 先在内存里发现配置错误

<<< @/../examples/mcp_labs/m16_hosts.py [mcp_labs/m16_hosts.py]

```text
('http', ['query_delivery'])
请在 URL 与启动命令中选一个
```

`tomllib.loads` 负责语法解析，工程中类似于把配置文件绑定到 Java 配置对象。随后检查 URL 和 command 是否恰有一个。两者并存时 TOML 语法仍可能合法，用户却无法从这个配置判断希望宿主启动程序还是连接服务。这里是本章的小型预检规则，无法替代客户端版本和实际连通性检查。

## 先核对接口，再用自然语言验收

联调使用隔离的 Codex CLI 0.153.4 app-server 直接连接本机服务。未设置上述单工具过滤时发现了四个只读工具。调用 `query_delivery` 查询 A17，返回 `isError=false`，结构化结果的 status 为 empty。这项验证覆盖了工具发现与执行，没有调用付费模型，也没有实测桌面界面。

可在客户端查看当前连接列表，支持斜杠命令的环境还可查看 `/mcp`。本步骤可能使用客户端本身的模型额度。将访问限定在练习服务和合成数据。

> 只用 delivery_lab 的 query_delivery 查询教学订单 A17。告诉我原始状态和它的含义，不要执行其他操作。如果没有该工具，请说明无法查询。

核对执行记录是否确实出现 `query_delivery`、参数 A17 和返回的 empty。正确解释是“查询成功，暂未查到发放记录”。如果只看到最后一句话，没有调用证据，不能确认接入成功。实验结束可禁用练习服务，停止自己的本地进程。

## 本地子进程怎么配置

选择 stdio 时，command 指向项目虚拟环境的 Python 解释器，args 依次提供脚本和参数。若用工程根目录的 `main_mcp.py`，需要传入 `--stdio`，否则程序会启动 HTTP 监听。工作目录由宿主确定，不能只凭 PyCharm 当前打开的项目猜测。可在 IDE 中查看项目解释器位置，确认宿主能找到脚本。两层参数分别传递，避免把整行命令塞进 command。

## 读旧教程时先对齐三个版本

| 关注点 | 旧资料里常见的做法 | 本篇采用 |
|---|---|---|
| 官方 Python SDK | 从官方 SDK v1 导入 FastMCP | v2 的 MCPServer，另有独立同名第三方项目，要核对包名 |
| 客户端 | 创建底层 ClientSession 并手动 initialize | 优先使用高层 Client 管理连接 |
| 协议 | 2025-11-25 及较早版本使用初始化握手 | 2026-07-28 按请求携带版本和能力，支持 server/discover |

宿主、协议和 Python SDK 都有各自的版本。升级 Python 库不会自动升级另一个应用内部的 MCP 客户端。新版协议要求服务器实现 `server/discover`，客户端可选择预先调用。抓包看到 `initialize` 时先核对实际协商的协议版本。支持兼容模式的 SDK 可以连接较早版本的对端。不要在已经按新版运行的请求上额外补一个旧版握手。

::: details 自测 · 工具在 Inspector 里可用，在 Codex 里看不到，应该先改哪一层？
先核对宿主的服务名、URL、当前项目是否受信、启用状态和工具允许列表，重新连接后再看发现结果。用相同的服务和身份对比两条轨迹。
:::

::: details 面试追问 · 只设置 enabled_tools 就能控制所有访问吗？
这是客户端对工具暴露范围的控制。任何被允许连接的其他客户端都可能有不同设置，服务端仍要对实际主体、动作和资源做授权。
:::

## 用客户端矩阵记录“能用到哪一层”

一个客户端能够列出工具，不代表它会消费资源、渲染模板、处理目录变化。对每个宿主，至少跑一条相同的 A17 查询，并填写下表。空白项保留为未验证，避免把 SDK 实测结果写成所有产品的共同能力。

| 环境 | 基本调用 | 目录变更 | 身份边界 |
|---|---|---|---|
| Python SDK 2.4.0，本篇回环实验 | 两个身份各查本人订单 | 监听确认后下线发放，下一次列举刷新 | 认证、范围、工具、对象分别检查 |
| SDK 显式 legacy，内存测试 | 本用例只验列举 | 2025-11-25 不能使用新版 listen | 服务器绑定课堂身份 |
| Inspector | 手工核对原始字段和调用历史 | 按安装版本实测 | 记录使用的测试身份 |
| Codex 等宿主 | 确认工具可见后再验证是否被模型选中 | 变更后观察是否需手动刷新 | 核对运行配置和授权提示 |

第一行对应 `try_mcp_remote.py` 和 `try_mcp_discovery.py`。第二行可运行 `tests/test_mcp_access.py` 的 test_legacy_fallback。后两行是手工验收项，宿主升级后应重新记录。

如果工具在 Inspector 里可调用，在宿主里却不出现，按“同一端点与身份 → 协议版本 → 工具允许列表 → 目录新鲜度 → 模型选择”依次核对。在确定工具已经交给模型之前，先别调整提示词。

## 自己动手

在 PyCharm 中运行 `mcp_labs/m16_hosts.py`。把示例里的 url 行替换为 `command = "python"`。保留 enabled_tools，再观察第一次打印的传输类型。

::: details 展开参考解法与验收结果
第一条应变为 `("stdio", ["query_delivery"])` 对应的元组。原脚本第二次检查会再追加一条 command，从而出现重复键的 TOML 解析错误。要单测“两者并存”，请把追加行也换成 URL。整个练习不需要写入真实配置。
:::

**传输协议、调试与客户端接入** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [Codex 接入文档](https://developers.openai.com/codex/mcp/) · [配置项参考](https://developers.openai.com/codex/config-reference/) · [SDK 迁移指南](https://py.sdk.modelcontextprotocol.io/migration/) · [2026-07-28 变更记录](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
