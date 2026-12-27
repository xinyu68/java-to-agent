# MCP 工具动态发现、缓存与变更通知

Alice 的客服台刚看到两个工具，发放查询却在她点击前下线了。另一位用户 Bob 本来就没有发放权限。两人共用一个客户端进程，怎样减少重复发现、避免工具串到别人的列表，并在服务更新时刷新界面？

先记住一个时间差。**列表说明上次查询时能看到什么，执行要按此刻的权限和服务状态重新判断。** 旧目录即使仍在有效期内，也不能单独决定放行。

## 同一个地址，为什么会有两份目录？

本章使用 Python 3.12、官方 `mcp==2.4.0` 和协议 `2026-07-28`。本地实验有两个工具。具备 `orders:read` 的身份可以查订单，额外具备 `delivery:read` 且功能上线时可以查发放。两人用不同 Client，共用一份进程内存储。

| 动作 | 返回的工具 | 服务实际收到的 tools/list 累计次数 |
|---|---|---:|
| Alice 订阅成功，强制刷新 | query_delivery、query_order | 1 |
| Alice 立即再读 | 同上 | 1 |
| Bob 首次读取 | query_order | 2 |
| 发放下线，Alice 收到通知后再读 | query_order | 3 |

第三步如果仍然只访问过一次，先检查 Bob 是否误用了 Alice 的私有缓存。最后一步如果没有回源，再检查通知是否已经被消费。两个问题都可能表现成“按钮不对”，排查的位置却不一样。

## 把列表与调用分开缓存

服务端给工具目录设置 `CacheHint(ttl_ms=60_000, scope="private")`，在线路上对应 `ttlMs` 和 `cacheScope`。60 秒是本例设置的最长可复用时间。这里只缓存 `tools/list`。发放状态随时可能变化，`tools/call` 的结果不在这套目录缓存里。

<<< @/../examples/mcp_workshop/gateway.py#client [mcp_workshop/gateway.py · 创建客户端]

`USERS` 存两个课堂身份和各自的作用域。`base` 由本机服务启动后给出，`store` 是同一份 `InMemoryResponseCacheStore()`。`partition` 是一段稳定的授权上下文标签。两个客户端连同一个地址时，SDK 由目标和分区等信息区分条目。这里的固定字段来自测试夹具。实际项目要在认证后绑定租户、主体、客户端、授权范围和策略版本，用无歧义的编码。不要使用原始令牌或模型给出的用户名。切换账号时关闭旧订阅并为新身份创建 Client。

| 调用参数 | 读旧缓存 | 写入符合缓存条件的新结果 | 本章用法 |
|---|---|---|---|
| `use` | 可以 | 可以 | 平时读目录 |
| `refresh` | 跳过 | 可以 | 首次订阅后、断线重连后 |
| `bypass` | 跳过 | 跳过 | 对照服务实际状态，不修改已有缓存 |

上表只讨论本例单页、没有额外 meta 的请求。带 meta 的请求要实际到达服务端。多页目录沿用[分页检查](./client)，收到变更时放弃拼到一半的旧列表，重新从第一页取得一致的目录。

<<< @/../examples/try_mcp_discovery.py#names [try_mcp_discovery.py · 只处理单页]

## 怎样等到真正的变更

先注册订阅，确认服务端同意，再强制读取初始快照。如果先读取再订阅，中间发生的变更就可能没有接收者。以下代码把发布变更也放在一个进程，方便控制先后。Client 与 Server 之间使用真实的回环 HTTP 连接。

<<< @/../examples/try_mcp_discovery.py#listen [try_mcp_discovery.py · 订阅与刷新]

1. `client.listen` 发起 `subscriptions/listen`，请求筛选项 `toolsListChanged=true`。进入上下文后查看 `sub.honored`。服务端未接受这一项时，改为定期重新列举或关闭依赖动态发现的功能。
2. 服务先修改目录状态，再用事件总线发布 `ToolsListChanged()`。这个事件对应 `notifications/tools/list_changed`，提醒客户端重新列举。它没有携带新工具的完整定义。
3. `anext(sub)` 消费一次通知。当前 SDK 会在交付该事件前完成对应的缓存失效处理。此后普通读取应该访问服务端。5 秒仅用于限制本次课堂等待。
4. 实际界面需要持续消费，退出时关闭订阅。进程内的总线只覆盖当前实例。多副本服务要使用共享的变更分发机制，或依靠有时限的回源策略。

<<< @/../examples/mcp_workshop/gateway.py#release [mcp_workshop/gateway.py · 发布变更]

**断开后怎样恢复。** 旧流上的通知不会自动补发。停止使用断线前的目录做新决策，重新建立订阅并等待确认，再用 `refresh` 从头列举。用户在连接断开期间可能已经被撤权。应用若对刷新做合并，刷新途中又收到变更时，要保留下一次刷新请求。

## 真实请求发生了几次？

[配套工程](../reference#mcp)中的 `try_mcp_discovery.py` 使用回环 HTTP 和临时端口，运行结束时关闭服务。不需要先启动 `main_mcp.py`。

```text [本机实测]
Alice ['query_delivery', 'query_order'] → ['query_order']
Bob 变更前 ['query_order']
服务端列举次数 {'alice': 2, 'bob': 1}
```

## 竞态实验：旧结果比通知更晚到

设 Alice 从旧目录发出了刷新请求，服务端已经取到两个工具，此时先不把结果发回客户端。管理员下线发放服务，客户端先收到目录变更通知，随后旧请求才返回。若简单按“最后到达者覆盖当前值”写缓存，发放按钮又会出现一分钟。

配套测试用两个 `asyncio.Event` 控制顺序。它们像两道可等待的信号，`wait()` 等信号，`set()` 发信号。`captured` 说明旧清单已经取到，`resume` 允许旧清单离开服务端。这样即使机器快慢不同，也能复现相同的先后关系。

| 时刻 | 旧请求 | 客户端此时知道什么 |
|---|---|---|
| 1 | 取到两项，发出 captured，等候 resume | 刷新还没结束 |
| 2 | 仍在等待 | 收到工具变更通知，旧缓存失效 |
| 3 | 收到 resume，返回旧的两项 | 旧请求的调用方仍会看到两项 |
| 4 | 已结束 | 新一次读取访问服务端，只剩 query_order |

::: details 对照配套测试的完整函数
这段位于 `tests/test_mcp_access.py`，沿用文件开头的导入。PyCharm 用 pytest 运行函数 `test_notification_overtakes_old_fetch` 时，pytest 自动提供 `monkeypatch`，临时替换服务端的列举方法，测试结束后恢复。`finally` 确保通知检查即使失败也会放行旧请求。

<<< @/../examples/tests/test_mcp_access.py#race [tests/test_mcp_access.py · 受控交错]
:::

`old.result()` 仍有旧工具，下一次 `names(client)` 却只返回订单工具，服务端实际被列举两次。SDK 防止这次旧请求把被清除的缓存重新写热。**已经交给业务线程的旧值仍要处理。** 如果页面还保留自己的目录副本，在请求前记下目录代数，收到通知时加一，回包时只接受代数仍一致的结果。Java 的 CompletableFuture 回调也需要这一层保护。

::: details 能否拿变更通知的条数当作工具增删次数？
不能。多次变化可能合并，通知也不告诉你哪个工具发生了什么变化。重新列举后，对比工具名和契约，再决定是否继续展示。若出现同名但字段变化，先重新验证适配器。
:::

## 目录有两页，旧第二页晚到了

假设本地以每个服务、身份、权限范围各自维护一份目录。`version` 是客户端计数器，收到一次失效信号就加一。它与协议版本、服务端游标都无关。下面把第一次请求的第二页故意扣住。

| 顺序 | 客户端手中的内容 | 可交给调用方的目录 |
|---|---|---|
| 1. 第一页返回 | 临时保存 `query_order`，接着取旧第二页 | 暂无 |
| 2. 收到变更通知 | 计数从 0 变为 1 | 暂无 |
| 3. 旧第二页返回 | 它属于 0，连同旧第一页作废 | 暂无 |
| 4. 从首页重来 | 收到 `query_order` 和新的 `query_receipt` | 两个工具同时可见 |
| 另一条分支，最后一次请求超时 | 刷新失败 | 暂无，不能交付半份 |

`fetch(cursor)` 在同一个已经核实的身份下请求一页。`cursor=None` 表示从头取。`draft` 只在当前刷新里使用，`names` 才是可对外提供的值。`asyncio.Lock` 使两次完整刷新轮流进行，通知处理不等待这把锁，否则会等到旧结果发布后才执行。

<<< @/../examples/try_catalog_pages.py#refresh [try_catalog_pages.py · 分页的发布条件]

```text
([None, 'old', None, 'new'], ('query_order', 'query_receipt'))
([None, 'old', None, 'new'], None)
```

左边列表是发给取页函数的四个游标，第二次出现 `None` 表示重新从首页开始。第一行得到新目录，第二行的最后一页超时，`names` 保持不可用。空元组则表示已经列举成功，只是没有工具。区分这两种情况可以避免错误提示“你没有权限”。

::: details 可选 · 怎样稳定地让通知先于旧回包到达
`requested` 用来确认第二页已请求，`release` 允许旧回包继续。两个事件排出了确定的顺序，无需猜网络延时。

<<< @/../examples/try_catalog_pages.py [try_catalog_pages.py]
:::

这段是应用侧的合成取页实验，前面的单页实验才使用 MCP SDK 和本机服务。这里选择最多重列三次，刷新失败暂时不展示工具。协议定义[分页游标](https://modelcontextprotocol.io/specification/2026-07-28/server/utilities/pagination)与[变更通知](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)，重列次数和失败后的显示办法由应用自己选。若没收到通知，本地代数不会变，真正执行时仍要重新授权。

## 已断开订阅，缓存里的入口还能用吗？

`test_cached_listing_cannot_grant_execution` 故意没有订阅通知。服务下线后，界面可能还保留原工具。下面的对照说明执行鉴权、强制刷新和旁路读取分别解决什么问题。

::: details 缓存内容与实际授权的变化

第一次普通读取仍有旧工具。实际调用被服务端拒绝，业务成功读取次数为零。强制刷新后只剩订单查询。重新上线后旁路读取能看见发放工具，再走普通读取仍得到旧的单工具目录。要更新它，使用 refresh。

`test_legacy_fallback` 将客户端显式设为 legacy，内存连接协商为 2025-11-25。新版 listen 在这里抛出 ListenNotSupportedError，普通 tools/list 仍可工作。旧协议有自己的列表通知机制，不能直接套用本章的订阅请求和 TTL 行为。
:::

**Resources、Prompts 与 MCP Client** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [工具目录与授权](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) · [订阅协议](https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/subscriptions) · [SDK 缓存](https://py.sdk.modelcontextprotocol.io/client/caching/) · [SDK 订阅](https://py.sdk.modelcontextprotocol.io/client/subscriptions/) · [旧版工具通知](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
