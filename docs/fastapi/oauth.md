# OAuth2、JWT 与 RBAC 权限系统

蓝队的编辑服务写入《采购指引》，蓝队查询服务读到了它。此时文档已经进入缓存。绿队拿到同一个文档编号，能否读到刚才的内容？

带着这个问题，把[上一章的教学令牌](./auth)、[异步事务](./async-orm)和[缓存](./cache)放进同一个本机服务。先预测三类拒绝分别发生在哪一层，再打开项目单步调试。

**本章换成租户共享文档。** 上一章的访问者是个人，读取键包含租户、用户名、编号。这里调用者是客户端应用，允许同租户中有读权限的应用共享文档。先做一次无数据库的权限计算，再到临时 SQLite 和 FakeRedis 上验证实际请求。真实 Redis 属于选修环境。

## 先分清这里有四种判断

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

## 第一次推演，编辑主动缩小权限

先看服务端的三张身份卡。客户端不能通过上传文档时多写一个 `tenant` 字段来变更归属。

| 客户端 ID | 租户 | 角色 | 可申请的范围 |
|---|---|---|---|
| `blue-editor` | blue | editor | read、write |
| `blue-reader` | blue | reader | read |
| `green-reader` | green | reader | read |

调用端以 HTTP Basic 提交客户端 ID 和演示口令 `demo-only`，表单的 `grant_type` 是 `client_credentials`。这是应用身份之间的请求，没有用户密码。下面是 `verify_extension.py` 里的实际调用方式。`api` 是已启动的 TestClient。

```python
result = api.post(
    "/token",
    auth=("blue-editor", "demo-only"),
    data={"grant_type": "client_credentials", "scope": "read"},
)
token = result.json()["access_token"]
response = api.post(
    "/documents",
    headers={"Authorization": "Bearer " + token},
    json={"titles": ["采购指引"]},
)
print(result.status_code, response.status_code)
```

```text
200 403
```

编辑角色有两个操作，本次只申请了读权限。交集只含 `read`。申请令牌成功，写入仍被拒绝。换成 `blue-reader` 直接申请 `write`，在申请环节就会得到 `400 invalid_scope`。

### 先在空文件写出判定条件

假设令牌已经通过验证，客户端和角色由服务端查到。用 `current` 表示当前角色权限，用 `granted` 表示令牌授权范围，用 `required` 表示接口所需权限。先自己写 `allowed`，再验证下面三个问题。

| 当前角色可用 | 令牌写明 | 接口要求 | 应允许吗 |
|---|---|---|---|
| read、write | read | write | 否，申请时主动缩小范围 |
| read | read、write | write | 否，签发后角色权限改变 |
| read | read、write | read | 是，仍有读取资格 |

::: details 运行三个断言，再给接口加上两个必需范围
```python
def allowed(current: set[str], granted: str, required: set[str]) -> bool:
    effective = current.intersection(granted.split())
    return required <= effective


assert not allowed({"read", "write"}, "read", {"write"})
assert not allowed({"read"}, "read write", {"write"})
assert allowed({"read"}, "read write", {"read"})
assert not allowed({"read"}, "read write", {"read", "write"})
```

`<=` 对集合表示“是子集”。如果只写 `bool(required & effective)`，最后一个断言会失败，因为只有一项满足时交集也可能非空。把这个结果对照 `extension/identity.py` 末尾的 `authorize`，其中 `required.scopes` 来自当前路由的 `Security` 声明。
:::

## 第二次推演，为什么不能相信自己解出来的 JSON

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

`jwt.decode` 的 `algorithms` 由服务端指定。`require` 防止缺少必要声明，`audience` 和 `issuer` 限定受众与签发者。通过了这些校验还要检查本地身份和权限。练习中撤掉某个角色的写权限，已有令牌中的 `write` 也不会让它重新获得写入能力。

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

在 PyCharm 打开 `tests/test_web_foundations.py`，右键 `test_role_change_with_warm_cache` 选 **Debug**。在 `extension/identity.py` 的 `effective = ...` 和 `extension/service.py` 的 `key = ...` 打断点。先观察 `required.scopes` 和交集，再看哪些请求会执行到缓存键。案例只改变进程内测试映射，`monkeypatch` 会在用例结束时恢复。

::: details 参考用例与断点观察
下面两个实验共用 `from fastapi.testclient import TestClient`、`from extension import identity`、`from extension import service as shared` 和 `from verify_extension import headers`。`headers` 负责向本机 `/token` 发起申请并返回 Bearer 请求头。`tmp_path` 与 `monkeypatch` 由 pytest 提供。

<<< @/../examples/tests/test_web_foundations.py#role [tests/test_web_foundations.py]

新标题 B 没有重复，仍返回 403。此时写接口尚未调用 `save_batch`。同一个客户端再读 A，`read` 仍在交集中，可以取到已有缓存。绿队也有 `read`，继续向后查时却使用绿队自己的缓存键和 SQL 条件。
:::

### 怎么证明蓝队第二次没查数据库

只看两次响应的标题无法知道有没有重复查询。现在保留真实的 SQLite 查询，用 `AsyncMock(wraps=...)` 给 `find_document` 记次数。先猜蓝队查两次、绿队查一次会得到几次数据库查找。

::: details 运行 test_tenant_lookup_count，查看每次传入的租户与编号
在前一段的导入基础上加 `from unittest.mock import AsyncMock`。要替换的是 `extension.service` 里实际使用的函数名。

<<< @/../examples/tests/test_web_foundations.py#lookup [tests/test_web_foundations.py]

`call.args[0]` 是会话，切片 `[1:]` 只保留租户和文档编号。应有两条记录，蓝队首次读取与绿队读取各一条。蓝队第二次直接命中缓存。若缓存键漏了租户，绿队可能读到蓝队数据，绿队的查库记录也会消失。
:::

### 单独验证缓存不可用

运行 `tests/test_extension.py` 的 `test_failed_cache_falls_back_to_database`。这个测试让缓存的读、写都抛出连接异常，主库保持正常。`read` 捕获读异常后继续执行带租户条件的查询，取到记录后尝试写缓存，写也失败，于是响应仍可返回文档并带 `X-Lab-Cache: unavailable`。

::: details 如果只有缓存 get 出错，响应头还一定是 unavailable 吗？
不一定。在测试副本里把 `("get", "set")` 换成 `("get",)`。此时读缓存失败，数据库查到文档后写缓存成功，当前实现会标记 `miss`。观察写缓存前后的断点，改正断言再重跑。因此仅看 `miss` 无法区分键不存在和第一次读取异常。需要统计读故障时应在读异常分支另记指标。
:::

## PyCharm 验收

解压[最新版示例](/workshop.zip)后打开 `document-workshop` 根目录。选择项目的 Python 3.12 解释器，先安装根目录 `requirements.txt`。右键 `verify_extension.py` → **Run**。无需预先启动服务器，也不会写入基础版文档库。

<<< @/../examples/verify_extension.py [verify_extension.py]

```text
冲突与重试 409 201
同租户读取 200 miss
同租户读取 200 hit
未认证、只读写入、跨租户读取 401 403 404
```

第一次整批写入重复标题失败，第二次可以写入 A 和 B，说明前一批没有偷偷留下一条 A。第一次读取会查数据库，第二次命中缓存。最后一个 404 特意放在命中缓存之后，测试已经预热时的隔离。

想看真实 HTTP 请求，可以单独启动 `main_extension.py`，打开 [本机接口文档](http://127.0.0.1:8023/docs)。在 PyCharm 中另建一个临时练习文件，运行下面的代码。窗口关闭后重启服务，临时库和旧令牌都会失效。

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
    added.raise_for_status()
    doc_id = added.json()["ids"][0]
    result = api.get(f"/documents/{doc_id}", headers=headers)
    print(result.status_code, result.json()["title"])
```

全新实例第一次输出 `200 采购指引`。原样再运行一次会在 `added.raise_for_status()` 报 409。改一个新标题再试。需要 PostgreSQL 和 Redis 时看[三种实验环境](../reference#extension)。

## 自己动手

业务增加一个只读归档服务 `blue-archive`。它应该能看蓝队文档、不能写、也不能看到绿队资料。给它增加身份映射，再加一个反例，验证自称属于绿队的请求会失败。

::: details 参考实现与验收条件
在 `clients` 里新增 `"blue-archive": Client("blue", "reader")`。在 `verify_extension.py` 的 `with TestClient(...)` 内、已有 `url` 后追加下面几行。

```python
archive = headers(api, "blue-archive")
assert api.get(url, headers=archive).status_code == 200
assert api.post(path, headers=archive, json={"titles": ["C"]}).status_code == 403
forged = {"tenant": "green", "titles": ["C"]}
assert api.post(path, headers=writer, json=forged).status_code == 422
```

最后一次故意使用有写权限的编辑身份，隔离请求体校验这一项变量。再给绿队增加编辑身份，创建一条绿队文档，让归档服务读取其编号，预期 404。配套的 `tests/test_extension.py` 还覆盖过期、错误受众、错误签发者、令牌缩权和缓存异常。
:::

延伸阅读 · [FastAPI 的 SecurityScopes](https://fastapi.tiangolo.com/advanced/security/oauth2-scopes/) · [OAuth 2.0 客户端凭据](https://www.rfc-editor.org/rfc/rfc6749.html#section-4.4) · [OAuth 安全最佳实践](https://www.rfc-editor.org/rfc/rfc9700.html) · [JWT 最佳实践](https://www.rfc-editor.org/rfc/rfc8725.html) · [PyJWT API](https://pyjwt.readthedocs.io/en/stable/api.html)
