# MCP Inspector 调试实战

你让 Agent 查 A17，它却说自己没有查询能力。是服务器没有注册工具，还是客户端没有加载工具，或模型拿到列表后选择了其他动作？先用独立客户端验证一次发现与调用，把模型选择这个变量拿掉。

## 先用 Python 客户端核对输入和结果

MCP Inspector 是官方提供的调试客户端。可以像调试 Java HTTP 接口时先用接口工具构造请求一样，手动指定方法和参数，再核对原始结果。本节先用 Python SDK 复现相同的查询，无需安装 Inspector 或配置模型。

脚本借用[本地服务](./stdio)和[临时 HTTP 入口](./http)。`list_tools()` 返回工具列表。选出 `query_delivery` 后读出必填字段，再逐个调用。工具契约规定订单号由一个大写英文字母和两位数字组成。

<<< @/../examples/mcp_labs/m15_inspector.py [mcp_labs/m15_inspector.py]

```text
query_delivery ['order_id']
A17 empty
D20 sent
T30 timeout
bad invalid
单工具 B01 not_found
Alice B01 工具错误
```

A17、D20 和 T30 的查询都得到可解析的业务对象。T30 把“发放系统超时”作为状态返回，MCP 通信本身成功。`bad` 对应的 `invalid` 是这个脚本收到 `is_error` 后打印的本地标签。调试其他工具时还需要看具体错误，不能将所有工具失败都归为参数非法。

## 同一个 B01，两种结果来自哪里？

把 Python 客户端与 Inspector CLI 2.20.0 分别接到同一台本机服务，查询相同的 `{"order_id":"B01"}`。两种客户端各读两次，使用 Node.js 24.22.1 运行 Inspector。

| 服务端实现 | Python SDK | Inspector CLI |
|---|---|---|
| `m13_stdio.py` 的单工具服务 | not_found | `isError=false`，业务状态 not_found |
| `make_server("alice")`，与 `main_mcp.py` 的身份和实现相同 | 工具错误 | `isError=true`，无可见记录 |

第一份服务的字典中没有 B01，返回普通查询结果。第二份绑定 Alice，B01 归 Bob，访问被拒绝。这组对照在本机临时端口完成，两个客户端在同一行使用完全相同的地址。差别来自服务实现。图形界面步骤单独列在下面。

## 可选 · 在 Inspector 图形界面查看报文

下面按官方 Web 客户端文档给出操作。它与上面的 Python 自检是两个独立入口。图形界面需要本机有符合官方要求的 Node.js 和 npx，首次获取工具需要联网。当前 Inspector 文档列出的 Node.js 起点是 22.23.4、24.22.1 或 26.12.1，按所选版本线核对。只学协议可以先跳过安装。

1. 在 PyCharm 右键运行工程根目录的 `main_mcp.py`，让窗口保持开启。它提供四个只读工具，包含本章对照用的 `query_delivery`。HTTP 地址是 `http://127.0.0.1:8765/mcp`。上面自检用的是临时端口，脚本结束后会关闭，不能拿它当这里的固定服务。
2. 已有 Inspector 的读者在 Servers 中添加 Streamable HTTP 服务，填入该地址。也可在 PyCharm 的 Settings → Tools → External Tools 新增一个本地工具，Program 选择本机的 `npx`，Windows 可选择 `npx.cmd`。Arguments 使用下面单独一行，运行该外部工具即可打开指向本机课堂服务的 Inspector。

```text [Arguments]
@modelcontextprotocol/inspector --server-url http://127.0.0.1:8765/mcp
```

3. 使用 Inspector 启动时打开的本机页面。不要把带有本次访问令牌的调试链接分享给别人。保持默认安全校验，连接自己刚启动的服务。
4. 在 Tools 里找到 `query_delivery`，先检查字段名和类型。在表单中填写 A17 并发起调用。若使用原始参数视图，填的是下面的参数对象，不包含外层 JSON-RPC 消息。

```json
{"order_id":"A17"}
```

5. 核对结构化结果中的 `order_id` 和 `status`，预期是 A17、empty。再试 D20 和 T30，比较 History 中各次结果。输入 bad 时界面可能在发送前就拦截，请区分本地校验和服务器返回的错误。
6. 在 Protocol 查看 `tools/list`、`tools/call` 对应的参数和结果，在 Network 观察 HTTP 状态与头部。调试结束断开连接，停止自己启动的测试服务。

## 复核结果

配套工程的固定 HTTP 服务已用 Node.js 24.22.1 与 Inspector CLI 2.20.0 进行工具联调。对 A17 的调用成功，关键字段如下。这里列出响应中的相关字段，图形界面的操作步骤按官方说明整理。

```json
{
  "structuredContent": {"order_id": "A17", "status": "empty"},
  "isError": false
}
```

## 从第一处偏差定位故障

| 观察 | 下一步 |
|---|---|
| 找不到 Tools 页 | 核实连接和服务端公布的能力 |
| Tools 页存在，目标工具不在其中 | 核实服务实例、当前身份与列表刷新 |
| 点击执行后没有 tools/call | 检查表单验证与客户端操作限制 |
| 收到工具错误 | 查实际参数、输入约束和工具内部失败 |
| 工具结果正确，Agent 仍答错 | 查宿主的工具筛选、结果回填及最终判定 |

若 Python 自检成功而固定服务连不上，优先确认连的是哪个进程。两个入口在本章的目的不同，共用的是发放查询契约。

::: details 明明工具描述正确，为什么还需要发一条真实请求？
列表描述只证明服务能公布契约。实际执行还涉及参数校验、资源可见性、下游状态和序列化。至少用一个已知输入核对一次返回值。
:::

::: details 怎么把手动调试转为回归测试？
记录脱敏的输入、关键结构和可接受的业务状态。用独立 Client 重放同样的请求，分别断言字段约束、工具错误和业务结果。保留原始请求编号便于排查同一运行，不要跨运行比较随机编号。
:::

## 给调试结果留一份可比较的记录

两个人都报告“Inspector 已连通”，其中一位调的是 PyCharm 启动的 HTTP 服务，另一位却启动了独立 stdio 子进程。先对齐复现条件，再讨论为什么列出的工具不同。下面是一份**记录格式示范**，可以直接抄到自己的问题单里。

```text [合成数据，无令牌]
目标        main_mcp.py 的回环 HTTP 端点
协商版本    从实际报文填写
课堂身份    Alice
目录        是否含 query_delivery，order_id 是否必填
请求        D20
观察        是否发出了 tools/call，是否存在 isError
预期        结构化结果的订单号为 D20，状态 sent
```

同一次排查再输入 bad。若界面提示字段不匹配，先看 History 中是否出现新的调用。没有出站请求，观察到的是表单校验。若有请求，对照返回的是 JSON-RPC 错误、工具错误，还是业务状态。记录三者中的哪一种，才有能力定位到客户端、协议层或业务实现。

当导出历史时，优先用虚构编号重做一次。移除授权头、连接地址里的敏感参数和私有正文。网页上的参数演示仅覆盖输入形状，不能证明目标服务真的执行了这些检查。

## invalid 和 timeout 为什么不能混在一起？

`A1` 比规定的订单号少一位数字，参数检查就会失败。T30 格式合法，工具正常执行后报告业务超时。前者需要修正参数，后者需要核实发放状态。

**传输协议、调试与客户端接入** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [MCP Inspector 官方说明](https://modelcontextprotocol.io/docs/tools/inspector) · [Inspector 图形界面](https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector/web) · [PyCharm 外部工具配置](https://www.jetbrains.com/help/pycharm/configuring-third-party-tools.html) · [工具契约与错误](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
