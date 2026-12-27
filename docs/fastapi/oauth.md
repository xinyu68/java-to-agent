# OAuth2、JWT 与 RBAC 权限系统

蓝队的编辑服务写入《采购指引》，蓝队查询服务读到了它。此时文档已经进入缓存。绿队拿到同一个文档编号，能否读到刚才的内容？

带着这个问题，把[上一章的教学令牌](./auth)、[异步事务](./async-orm)和[缓存](./cache)放进同一个本机服务。沿着一条请求看清三道判断，先看调用者是谁，再看允许做什么，最后看它能操作哪一条数据。

**本章换成租户共享文档。** 上一章的访问者是个人，读取键包含租户、用户名、编号。这里调用者是客户端应用，允许同租户中有读权限的应用共享文档。先做一次无数据库的权限计算，再到临时 SQLite 和 FakeRedis 上验证实际请求。真实 Redis 属于选修环境。

## 先分清这里有四种判断

OAuth 2.0 是授权框架，JWT（JSON Web Token）是这里使用的令牌格式，RBAC 指基于角色的访问控制。`scope` 表示本次令牌获准的操作范围。三者可以组合使用，一个概念不能替另一个作保证。

| 概念 | 本例怎么做 | 它回答的问题 |
|---|---|---|
| OAuth 2.0 | 受信任的服务用客户端凭据向 `/token` 申请访问令牌 | 调用方如何取得授权 |
| JWT | 校验签名、签发者、受众、主体、签发与过期时间 | 谁签发，给哪个服务使用，现在是否有效 |
| RBAC | 角色映射至允许的操作，再与本次令牌范围取交集 | 当前身份能不能写 |
| 资源隔离 | 用可信身份对应的租户同时约束缓存键和数据库查询 | 这个身份能不能看这一份资料 |

如果你用过 Spring Security，可以把验签联想到资源服务器的令牌验证，把接口检查联想到方法授权。业务查询仍需带上租户范围。一个有 `read` 权限的服务也可能找不到这个资源。

::: warning 只用于回环地址和合成文档
这里模拟服务调用服务。三个客户端和共享演示口令都是公开教学数据，任何拿到示例的人都能扮演编辑。签发和验签为了便于断点调试放在同一进程，每次启动重新生成签名密钥。只绑定 `127.0.0.1`，不要放进公网环境或传真实资料。

正式系统使用受信任的身份服务、受保护的传输、独立凭据和密钥轮换。网页用户登录另学授权码流程与 PKCE，不能把客户端密钥放到浏览器，也不要让前端收集用户密码换取令牌。
:::

## 申请了读取权限，为什么写入时会被拒绝

先看服务端的三张身份卡。客户端不能通过上传文档时多写一个 `tenant` 字段来变更归属。

| 客户端 ID | 租户 | 角色 | 可申请的范围 |
|---|---|---|---|
| `blue-editor` | blue | editor | read、write |
| `blue-reader` | blue | reader | read |
| `green-reader` | green | reader | read |

调用端以 HTTP Basic 提交客户端 ID 和演示口令 `demo-only`，表单的 `grant_type` 是 `client_credentials`。这是应用身份之间的请求，没有用户密码。`/token` 会返回 `access_token`，客户端随后把它放进 `Authorization: Bearer …` 请求头。下面把两次 HTTP 操作按顺序列出来，省略演示口令的编码和令牌原文。

| 时序 | 发送给哪个端点 | 身份和请求内容 | 结果 |
| --- | --- | --- | --- |
| 1 | `POST /token` | Basic 客户端 `blue-editor`，表单中 `grant_type=client_credentials`、`scope=read` | 200，签发只读令牌 |
| 2 | `POST /documents` | 上一步的 Bearer 令牌，JSON 为 `{"titles":["采购指引"]}` | 403，没有写入 |

编辑角色有两个操作，本次只申请了读权限。交集只含 `read`。申请令牌成功，写入仍被拒绝。换成 `blue-reader` 直接申请 `write`，在申请环节就会得到 `400 invalid_scope`。

### 取交集，再判断是否包含全部必需操作

假设令牌已经通过验证，客户端和角色由服务端查到。用 `current` 表示当前角色权限，用 `granted` 表示令牌授权范围，用 `required` 表示接口所需权限。获准的操作必须两边都允许，所以取集合的交集。

| 当前角色可用 | 令牌写明 | 接口要求 | 应允许吗 |
|---|---|---|---|
| read、write | read | write | 否，申请时主动缩小范围 |
| read | read、write | write | 否，签发后角色权限改变 |
| read | read、write | read | 是，仍有读取资格 |

`granted.split()` 把空格分开的令牌范围拆成列表。`intersection` 只留下双方共有的内容。`required <= effective` 对集合表示“所需的每一项都在可用集合里”。这段代码只演示已经确认身份后的授权计算，不接触真实令牌。

```python
def allowed(current: set[str], granted: str, required: set[str]) -> bool:
    effective = current.intersection(granted.split())
    return required <= effective


print(allowed({"read", "write"}, "read", {"write"}))
print(allowed({"read"}, "read write", {"write"}))
print(allowed({"read"}, "read write", {"read"}))
print(allowed({"read"}, "read write", {"read", "write"}))
```

```text
False
False
True
False
```

第四行是一个需要两项权限的接口。当前只有读权限，判断“交集是否非空”会误放行，使用子集判断才能发现写权限缺失。`extension/identity.py` 的 `authorize` 从路由的 `Security` 声明中得到 `required.scopes`，使用的就是这个判断。

## 为什么读取 JWT 的 JSON 还不能确认身份

下面是便于阅读的载荷示意。时间用相对关系表示，真实值是以秒计的整数。

```text [经过简化的令牌载荷]
iss    local-teaching-issuer
aud    document-service
sub    blue-reader
scope  read
iat    签发时刻
exp    签发时刻加 300 秒
```

JWT 的载荷可以被读取。禁止把文档原文、密码、签名密钥放进去。拿到字符串后，服务端先按自己的配置限定算法，验证签名和声明，再用 `sub` 找到本地有效身份。最后通过 `SecurityScopes` 获取当前路径所要求的操作。

::: details 阅读签发和校验的完整代码
<<< @/../examples/extension/identity.py [extension/identity.py]
:::

`jwt.decode` 的 `algorithms` 由服务端指定。`require` 防止缺少必要声明，`audience` 和 `issuer` 限定受众与签发者。通过了这些校验还要检查本地身份和权限。当前角色失去写权限后，已有令牌中的 `write` 也不会让它重新获得写入能力。

| 现象 | 拦截点 | 先检查 |
|---|---|---|
| 令牌端点 401 | 客户端认证失败 | 账号、演示口令、HTTP Basic |
| 资源端点 401 | 缺失、过期、错误签名或受众 | Bearer 头、时间、是否重启 |
| 资源端点 403 | 已识别身份，操作权限不足 | 当前角色和令牌授权范围 |
| 资源端点 404 | 当前租户下找不到资源 | 身份归属、编号和查询条件 |
| 写入 409 | 同租户内标题唯一约束冲突 | 整批数据及已有记录 |
| 写入 422 | 请求结构不符合约定 | 空白标题、批量上限、额外字段 |

## 缓存命中也必须经过授权

先执行 `Security(authorize, scopes=["read"])`。再由服务端组合缓存键，未命中才查询数据库。假设两队请求的是 7 号文档，`run` 代表本次运行独有的命名空间。

```text [一次读请求的两条路径]
blue-reader   → docs:run:blue:7  → 缓存命中 → 200
green-reader  → docs:run:green:7 → 查 tenant=green 且 id=7 → 404
```

只写 `docs:7` 会让第二个请求绕过数据库里的隔离条件。只改缓存键也不够，未命中分支的 SQL 仍需要租户条件。这里租户内所有读者共享可见性，如果改成文档级授权，命中之前也要重新判断权限，并为权限变更设计失效机制。

::: details 查看接口、事务、依赖和缓存的完整实现
<<< @/../examples/extension/service.py [extension/service.py]
:::

这个小服务只允许追加文档，标题在同租户内唯一。先提交整批数据再返回编号。读取时数据库会话结束后才写缓存。若业务允许在线编辑或删除，就要额外考虑失效与并发写入，不能照搬当前策略。

## 在原令牌有效期内撤掉写权限

用同一枚蓝队编辑令牌先写入，再读一次预热缓存。此时只撤去当前角色的 `write`，**不重新签发**。几秒内依次发起写入、蓝队读取、绿队读取。三次结果应该是 403、200 命中缓存、404。若重新取令牌，就无法判断旧令牌是否仍能绕过最新权限。

配套 `tests/test_web_foundations.py` 中的 `test_role_change_with_warm_cache` 只改变进程内测试映射，`monkeypatch` 在用例结束时恢复它。写操作停在有效权限判断，蓝队读操作和绿队读操作则都进入了缓存键计算。两次读取的租户不同，所以目标键也不同。

::: details 配套测试节选 · 角色变化和已预热的缓存

下面两个实验共用 `from fastapi.testclient import TestClient`、`from extension import identity`、`from extension import service as shared` 和 `from verify_extension import headers`。`headers` 负责向本机 `/token` 发起申请并返回 Bearer 请求头。`tmp_path` 与 `monkeypatch` 由 pytest 提供。

<<< @/../examples/tests/test_web_foundations.py#role [tests/test_web_foundations.py]

新标题 B 没有重复，仍返回 403。此时写接口尚未调用 `save_batch`。同一个客户端再读 A，`read` 仍在交集中，可以取到已有缓存。绿队也有 `read`，继续向后查时却使用绿队自己的缓存键和 SQL 条件。
:::

### 怎么证明蓝队第二次没查数据库

只看两次响应的标题无法知道有没有重复查询。现在保留真实的 SQLite 查询，用 `AsyncMock(wraps=...)` 给 `find_document` 记次数。蓝队先查两次，绿队再查一次。实际数据库查询只有两条，蓝队和绿队各一次。

::: details test_tenant_lookup_count 怎样记录传入的租户与编号
这里的 `AsyncMock` 来自 `unittest.mock`。要替换的是 `extension.service` 里实际使用的函数名。

<<< @/../examples/tests/test_web_foundations.py#lookup [tests/test_web_foundations.py]

`call.args[0]` 是会话，切片 `[1:]` 只保留租户和文档编号。应有两条记录，蓝队首次读取与绿队读取各一条。蓝队第二次直接命中缓存。若缓存键漏了租户，绿队可能读到蓝队数据，绿队的查库记录也会消失。
:::

### 单独验证缓存不可用

`tests/test_extension.py` 中的 `test_failed_cache_falls_back_to_database` 让缓存的读、写都抛出连接异常，主库保持正常。`read` 捕获读异常后继续执行带租户条件的查询，取到记录后尝试写缓存，写也失败，于是响应仍可返回文档并带 `X-Lab-Cache: unavailable`。

::: details 如果只有缓存 get 出错，响应头还一定是 unavailable 吗？
不一定。如果只有 `get` 失败，随后数据库查到文档、缓存写入成功，当前实现就标记为 `miss`。

因此仅看 `miss` 无法区分键不存在和第一次读取异常。需要统计读故障时应在读异常分支另记指标。
:::

## 同一个应用里的冲突、重试与缓存

下表和代码展示同一次运行。配套工程的 PyCharm 入口是 `verify_extension.py`，它使用 `extension/service.py` 的应用工厂。工厂在临时目录创建 SQLite 库和进程内缓存，加载上面的身份模块与迁移规则，不会写入基础版文档库。

| 请求 | 调用者 | 发生的事 |
| --- | --- | --- |
| 写入 A、A | 蓝队编辑 | 同租户标题冲突，整批回滚 |
| 写入 A、B | 同一编辑 | 201，取得 A 的编号 |
| 连续读取 A 两次 | 蓝队查询 | 第一次从数据库读，第二次读缓存 |
| 读、写、跨租户读取 | 未认证、只读客户端、绿队查询 | 依次为 401、403、404 |

::: details 工程入口 · 测试客户端与临时库

`headers` 向 `/token` 申请教学令牌。`auth` 携带客户端身份，`data` 携带表单，后续调用用 `headers` 传回 Bearer 令牌。`X-Lab-Cache` 是这个示例服务专门返回的观测字段。

<<< @/../examples/verify_extension.py [verify_extension.py]

```text
冲突与重试 409 201
同租户读取 200 miss
同租户读取 200 hit
未认证、只读写入、跨租户读取 401 403 404
```

:::

第一次整批写入重复标题失败，第二次可以写入 A 和 B，说明前一批没有偷偷留下一条 A。第一次读取会查数据库，第二次命中缓存。最后一个 404 特意放在命中缓存之后，测试已经预热时的隔离。

## 只读归档服务能查到已缓存的绿队文档吗

新增的课堂身份 `blue-archive` 只属于蓝队，角色是 `reader`。测试让两个租户各保存一份同名《手册》，先由绿队读取自己的记录填好缓存。再用蓝队归档身份依次调用。

| 调用 | 结果 | 原因 |
| --- | --- | --- |
| 读取蓝队编号 | 200 | 角色允许，记录属于蓝队 |
| 读取刚才预热的绿队编号 | 404 | 只能查蓝队键和蓝队记录 |
| 写入一篇标题 C 的文档 | 403 | 归档身份只有读权限 |
| 换蓝队编辑，正文额外带 `tenant: green` | 422 | 这次具备写权限，但请求模型拒绝客户端传入租户 |

::: details 配套回归测试 · 授权和数据归属分别验证

`tests/test_extension.py` 中的 `api` 夹具给每条测试创建独立服务。`monkeypatch.setitem` 只在这条测试期间加入两个合成身份，测试结束后自动还原。`headers` 和前面的工程入口使用同一函数。

<<< @/../examples/tests/test_extension.py#archive [tests/test_extension.py]
:::

::: details 可选的本机 HTTP 客户端

`main_extension.py` 在本机 8023 端口启动一个临时服务。以下是与该服务配对的完整客户端，依赖 `httpx`。它使用的是**仅供本机演示的公开凭据**，服务重启会重建临时库和签名密钥。

```python
import httpx

with httpx.Client(base_url="http://127.0.0.1:8023", trust_env=False) as api:
    auth = api.post(
        "/token",
        auth=("blue-editor", "demo-only"),
        data={"grant_type": "client_credentials"},
    )
    auth.raise_for_status()
    token = auth.json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    added = api.post("/documents", json={"titles": ["采购指引"]}, headers=headers)
    if added.status_code == 409:
        print("同租户标题已存在")
    else:
        added.raise_for_status()
        doc_id = added.json()["ids"][0]
        result = api.get(f"/documents/{doc_id}", headers=headers)
        print(result.status_code, result.json()["title"])
```

全新服务第一次输出 `200 采购指引`。在同一服务再次提交相同标题，第二次输出“同租户标题已存在”。[不同运行环境](../reference#extension)还介绍了 PostgreSQL 和 Redis 版本。
:::

延伸阅读 · [FastAPI 的 SecurityScopes](https://fastapi.tiangolo.com/advanced/security/oauth2-scopes/) · [OAuth 2.0 客户端凭据](https://www.rfc-editor.org/rfc/rfc6749.html#section-4.4) · [OAuth 安全最佳实践](https://www.rfc-editor.org/rfc/rfc9700.html) · [JWT 最佳实践](https://www.rfc-editor.org/rfc/rfc8725.html) · [PyJWT API](https://pyjwt.readthedocs.io/en/stable/api.html)
