# MCP 自动化测试与故障排查

“本地测试通过，接入宿主却找不到工具。”如果测试把客户端和服务放在同一进程，它可能根本没启动过子进程，也没向 HTTP 端点发送请求。本章把**同一组断言**放到三条路径上运行，从差异判断故障位置。

## 五种输入分别能发现什么

测试对象是综合项目的只读工具 `query_delivery`。课堂身份是 Alice，A17 可见，B01 属于 Bob。A17 和 D20 都能查询成功，但一个查空，一个已发放。

| 参数 | 预期 | 可发现的问题 |
|---|---|---|
| `{"order_id":"A17"}` | 成功，业务状态 empty | 工具发现、返回结构或业务映射错误 |
| `{"order_id":"D20"}` | 成功，业务状态 sent | 所有订单都被错误地映射为 empty |
| `{"order_id":"bad"}` | 调用失败 | 输入约束缺失 |
| `{"order_id":"A17","owner":"bob"}` | 调用失败 | 额外字段被悄悄接收或忽略 |
| `{"order_id":"B01"}` | 调用失败且不返回订单内容 | 数据权限遗漏 |

这里对后三种情况都检查 `is_error` 和结构化数据是否为空，这是本项目服务端的具体约定。并非任何非法请求都能获得完整的工具结果。畸形的 JSON-RPC 或传输中断应在不同层处理。

## 同一段测试跑三遍

`check` 接收一个客户端可识别的目标。进程内传入服务对象，stdio 传入当前解释器和脚本，HTTP 传入临时地址。无需在 PyCharm 中提前运行其他入口。

<<< @/../examples/mcp_labs/m23_testing.py [mcp_labs/m23_testing.py]

```text
进程内 2026-07-28 通过
stdio 2026-07-28 通过
HTTP 2026-07-28 通过
```

SDK v2 的 `Client(server)` 默认可以直接分发调用，跳过 JSON-RPC 封装。第二行真正启动 Python 子进程，第三行让 Uvicorn 在本机分配临时端口。三条路径得到相同结果，才说明这套契约在三种环境下都成立。

::: details 展开启动子进程和临时服务的实现
<<< @/../examples/mcp_workshop/local.py [mcp_workshop/local.py]
:::

## 对照原始报文排错

打开[协议回放](./protocol)先看工具列表的响应。找到 query_delivery，确认参数名是 order_id，再看最后一帧的 structuredContent。若手上的报文不同，按照下表向前追。

| 表象 | 先检查 | 下一步 |
|---|---|---|
| 直接调用通过，stdio 一直等 | 解释器、脚本入口、子进程退出码 | 看 stderr，确认 stdout 每行都是协议消息 |
| HTTP 服务已启动却 404 | URL 是否含 /mcp | 核对端口和挂载路径 |
| HTTP 返回 401 或 403 | 身份、授权范围、Origin | 区分认证与具体资源归属 |
| 能发现工具，调用失败 | 工具输入 Schema、错误标志 | 比对缺失字段、类型和额外字段 |
| 只在旧客户端失败 | 实际协商版本 | 查[兼容性对照](./hosts)，不要把两版请求流程混用 |
| 回复串到另一订单 | 调用编号和业务编号 | 拒绝不匹配的回应，停止推进图 |

## 构造真正的故障

`tests/test_mcp.py` 里有三组测试。它们都检查同一件事，业务状态到底有没有写进图。

- `test_real_deadline` 让真实 HTTP 请求等待 0.6 秒，客户端只等 0.1 秒。预期抛出 deadline，区别于 T30 正常回复的业务超时。
- `test_disconnect` 先成功查一次 A17，关闭 HTTP 服务，再用原客户端重查。若 0.3 秒的等待预算先耗尽，会得到 `deadline`。若操作系统先拒绝连接，SDK 的后台任务可能在退出客户端时报告包含 `ConnectError` 的异常组。两种情况下都不能返回 `empty`。
- `test_rejected_observation` 注入错单响应和陌生状态。即使业务时钟已是 10:20，图也不能补出一条 empty 或创建工单。

`except* ConnectError` 只匹配异常组里对应的连接错误。只有服务已经停止才接受这个结果。第一次查询时连接不上，或同一组里还有其他错误，测试仍会失败。

::: details 展开测试代码，查看断言位置
<<< @/../examples/tests/test_mcp.py [tests/test_mcp.py]
:::

::: details 只检查返回体不为空，能发现 A17 的结果串成 T30 吗？
不能。两者都是合法订单号。除了校验结构，还要将返回编号与当前请求比较，再校验状态枚举。
:::

::: details 怎样避免依赖一个碰巧空闲的端口？
测试先绑定回环地址与端口 0，让操作系统分配端口。把同一个已绑定的 socket 交给服务，等启动完成才发请求，结束时关闭它。这样避免“先查空闲端口、关闭后再抢占”的竞争窗口。
:::

## 让测试能区分一次碰巧成功与正确的并发行为

直接连点两次按钮，很难复现“旧目录覆盖新版”。测试会固定事件顺序，再检查相同的断言。`tests/test_mcp_access.py` 只依赖本机 SDK、临时端口与合成身份。

| 测试名 | 故意改变的条件 | 成功标准 |
|---|---|---|
| `test_two_partitions_and_refresh` | 两个主体共用内存缓存 | 目录不同，变更后 Alice 回源，Bob 无法复用前者的结果 |
| `test_notification_overtakes_old_fetch` | 挡住旧回包，等下线通知先到 | 旧调用仍得到旧快照，之后的读取只见当前工具 |
| `test_cached_listing_cannot_grant_execution` | 不开监听，保留旧目录 | 发放下线后调用失败，业务成功读取数为 0 |
| `test_concurrent_users_and_renewal` | 并发列举，断开期间改变目录 | 重连后重新确认并主动刷新 |
| `test_legacy_fallback` | 强制协商旧协议 | 新版 listen 被拒绝，普通列举仍然工作 |

如果第二行不稳定，检查测试是否在等通知确认之前就发布变更，或在服务端已经放行旧响应之后才设置阻塞点。实验使用 Event 固定先后，外层保留超时。超时是失败上限，不能用一段固定等待替代“已收到通知”这个条件。

## 如果只测 A17，会漏掉什么

假设转换层把所有成功响应都写成 `empty`。A17 通过，三种错误输入仍会被拒绝，乍一看没有问题。D20 此时返回 `empty`，与已发放的 `sent` 不符，第一条进程内路径就能发现错误。这里应该先看状态转换。

如果进程内和 stdio 都通过，只有 HTTP 在拿到结果前超过本地时限，排查方向就变成了端点、网络和剩余时间。`tests/test_mcp.py` 还单独覆盖了截止时间。它和 T30 的差异在于，T30 收到了一个明确写着 `timeout` 的业务结果。

**Agent 集成与综合实战** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [SDK 的进程内与兼容模式](https://py.sdk.modelcontextprotocol.io/migration/) · [stdio 消息边界](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio) · [Streamable HTTP 规范](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)
