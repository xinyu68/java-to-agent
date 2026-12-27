# 企业远程 MCP 服务与授权集成

公司已有单点登录和订单服务，现在要把“查订单类型、查发放状态”交给不同的客户端。客服 Alice 能查自己的 A17 并看发放，Bob 能查自己的 B01，却没有发放权限。谁签发凭据？谁决定工具是否可以调用？工具已经公开时，谁决定具体订单能不能查？

沿一条受保护的 Streamable HTTP 连接回答三个问题。本章在本机真实运行资源服务器、中间件、两个 MCP 客户端和元数据请求。授权服务器与用户登录用合成身份代替，**不会连接企业账号，也不会请求真实令牌**。

## 先确定责任与地址

| 参与者 | 本例 | 接到企业系统时负责什么 |
|---|---|---|
| MCP 客户端 | 把课堂凭据交给 SDK | 在获准目标建立连接，使用授权库管理令牌与续期 |
| 授权服务器 | `https://issuer.invalid`，仅作标识 | 登录、授权、签发令牌，发布受信任的元数据 |
| MCP 资源服务器 | 临时地址加 `/mcp` | 验证令牌适用范围、拒绝无权访问的工具 |
| 业务层 | 两笔合成订单 | 按可信主体、当前租户与订单共同查询 |

生产环境应使用 HTTPS。本章的 HTTP 仅在回环地址上运行。令牌只适用于签发时指定的资源，面向站点前端的登录凭据未必能用于 MCP。MCP 服务之后若要调用 Java 订单 API，应按双方授权设计另取下游凭据并保留真实操作者，不能原样透传收到的 Bearer。

## 从第一次 401 走到资源元数据

假设端点为 `https://orders.example/mcp`。受保护的资源可在首次 401 中通过 `WWW-Authenticate` 指出受保护资源元数据地址。这里是删减后的示意。

```text [HTTP 响应头示意]
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer resource_metadata="https://orders.example/.well-known/oauth-protected-resource/mcp"
```

```json [受保护资源元数据示意]
{
  "resource": "https://orders.example/mcp",
  "authorization_servers": ["https://issuer.example"],
  "scopes_supported": ["orders:read"]
}
```

1. 客户端依据受信配置与授权规范校验资源标识和目标地址，检查元数据是否对应原来要访问的服务。对跳转和目标网络设置边界。缺少挑战参数时按规范查找约定的元数据路径。
2. 从允许的授权服务器中选择签发方，读取并核验其授权服务器元数据。授权端点和令牌端点由该元数据提供。资源说明文档本身不能签发令牌。
3. 交互式授权交给合规 OAuth 客户端库，使用授权码与 PKCE，绑定授权发起时的签发方、回调和会话。按 MCP 授权规范在授权和换取令牌时指明受保护资源。需要额外权限时向用户说明用途再申请。
4. 携带面向该资源的访问令牌重新请求。若用户拒绝或作用域仍不足，结束相应动作。切换用户或权限版本时重新建立[目录缓存分区](./discovery)。

### 这几步里哪些真的跑了

脚本先发一条未认证的 POST。中间件在进入工具路由前返回 401。然后验证挑战头只指向预期的本机路径，读取元数据。最后发出两个请求，分别携带面向另一资源的课堂凭据和没有基础权限的课堂凭据。三次请求都不需要真实 OAuth 登录页。

<<< @/../examples/try_mcp_remote.py#challenge [try_mcp_remote.py · 验证挑战和拒绝路径]

测试里只请求预先构造的地址。`assert` 用来检查课堂结果，不能拿它代替线上访问控制。真实服务还要处理网络错误、无效元数据、回调被取消、令牌过期、用户切换和服务方暂时不可用等情况。

## 资源服务器怎样接 SDK

在 `mcp_workshop/gateway.py` 中，`BASIC` 对应 `orders:read`，`DETAIL` 对应 `delivery:read`。服务器把基础要求放在 HTTP 中间件，工具差异放在分派层。

<<< @/../examples/mcp_workshop/gateway.py#auth [mcp_workshop/gateway.py · 资源、基础作用域与缓存配置]

`resource_server_url` 是本资源自己的地址，`issuer_url` 表示签发方。这里显式启用 `validate_token_resource`，SDK 按验证器给出的 `AccessToken.resource` 检查令牌是否面向本服务。若验证器无条件把每一个外来令牌的资源字段改填为当前 URL，这道检查就失去了意义。

::: details 展开测试替身 · 它能证明什么
<<< @/../examples/mcp_workshop/gateway.py#verify [mcp_workshop/gateway.py · 只接受固定合成样本]

`lab-other` 具有基本范围，但对应另一资源。服务器必须拒绝。未知样本返回 None。这里已预先知道每个样本的身份和声明。替换为真实验证器时，必须通过可信授权服务或成熟验证库获取已验证的主体、签发方、受众、过期时间和作用域。验证失败或无法确认有效性时，停止访问。

本实验覆盖中间件在这些声明下的判断。它不验证签发、签名、浏览器回跳、令牌轮换或企业身份平台。
:::

## 工具发现、调用与数据读取

如果 Bob 的工具列表里没有发放查询，服务端依然要校验他的直接调用。客户端可能缓存着旧目录，也可能按配置直接请求一个工具。

<<< @/../examples/mcp_workshop/gateway.py#policy [mcp_workshop/gateway.py · 目录与执行使用同一套策略]

`allowed()` 取当前请求的认证上下文，不从工具参数读取用户。`list_tools` 过滤列表，并用严格的 Order 模型发布输入约束。`call_tool` 再检查一次准入和参数。这个类不把令牌保存在 Server 成员上，两个主体并发请求也不必轮流修改一个“当前用户”字段。

最后一次检查在业务查询中。A17 属于 Alice。Bob 即便能执行订单查询，读取 A17 时仍要收到统一的不可见结果。Java 服务可在仓储层绑定主体和租户，例如下面的教学查询。所有占位符都通过参数绑定，其中主体和租户来自认证上下文。仅在返回有权限的数据后再构造简化的结果 DTO。

```sql [实现归属检查的一种方式]
SELECT order_id, kind
FROM orders
WHERE tenant_id = ? AND owner_id = ? AND order_id = ?
```

## 四个请求实际停在哪一层？

[配套工程](../reference#mcp)里的 `try_mcp_remote.py` 使用临时回环端口。脚本创建客户端、验证结果并自动关闭连接。默认入口 `main_mcp.py` 仍是单身份课堂服务，不会被此实验修改。

<<< @/../examples/try_mcp_remote.py#authorize [try_mcp_remote.py · 四个 MCP 工具请求]

```text [本机实测]
缺凭据、资源不符、缺范围 [401, 401, 403]
发放、缺工具范围、跨用户、本人 ('empty', True, True, '普通')
```

| 现象 | 停在哪一层 | 如何处理 |
|---|---|---|
| 未带凭据或资源不符，401 | HTTP 认证 | 检查目标资源与授权流程，避免重复发送同一份无效凭据 |
| 没有 orders:read，403 | HTTP 范围检查 | 停止功能或经用户同意重新授权 |
| Bob 查 B01 发放，is_error 为真 | 工具准入 | 订单归属正确，仍缺发放权限 |
| Bob 查 A17 类型，is_error 为真 | 对象访问 | 不展示他人记录，日志也不记录正文 |
| Alice 查 A17 发放，结果 empty | 业务查询成功 | 在授权范围内确实没有发放记录 |

本例把**单个工具**权限不足表示为应用级工具错误，宿主只停止操作。若要触发 OAuth 客户端的标准增量授权，需要在合适的 HTTP 层按规范返回带作用域的 `403 insufficient_scope` 挑战。模型读到一段错误文本不会自动完成重新授权。

::: details Java 网关已经校验了登录，MCP 服务还检查什么？
确认网关到应用的身份传递机制可信，凭据面向本资源，作用域匹配工具，当前用户在该租户内有权查看这条记录。日志保留请求号、决策层级和脱敏错误分类。原始令牌、提示词和订单正文不进入普通访问日志。
:::

## 服务仍在线，只有 Alice 被撤掉发放权限

上面的拒绝来自不同身份。现在只改变 Alice 的授权，服务开关、订单和工具名称都不变。每个 Catalog 实例保留一份独立的教学授权集合，验证器按这次请求重新读取它。这里没有修改真实令牌或操作真实账号。

<<< @/../examples/mcp_workshop/gateway.py#revoke [gateway.py · 只收回一项权限]

`discard` 只移除 `delivery:read`，留下 `orders:read`。本例故意让旧客户端错过目录变化。若它仍能读发放，便说明服务器过度信任了历史目录。

<<< @/../examples/try_mcp_remote.py#revoke [try_mcp_remote.py · 从旧连接再查一次]

```text
撤权前 ['query_delivery', 'query_order'] 旧缓存 ['query_delivery', 'query_order']
发放读取新增 0，新目录 ['query_order'] 订单类型 普通
```

1. 撤销前，Alice 看得到两项工具，客户端把目录放入私有缓存。
2. 撤销后，旧界面仍有两个按钮。实际调用时，服务重新校验当前授权，工具返回错误，成功读取计数没有增加。
3. 用更新后的权限集合构造新的缓存分区，目录只剩订单查询。Alice 仍能读到 A17 是普通商品。

这是可即时变更的模拟验证器。真实系统如果只离线验证长期有效的令牌，还需明确定义权限变更何时生效。刷新客户端目录可以减少误点，服务端的重新核权决定能否读取。

**MCP 企业级工程实践** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [MCP 授权规范](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) · [受保护资源元数据](https://www.rfc-editor.org/rfc/rfc9728.html) · [Python SDK 身份分区](https://py.sdk.modelcontextprotocol.io/client/caching/)
