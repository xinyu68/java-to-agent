# 完整服务与 Docker 部署

一位读者刚保存的笔记，重启后还能读到吗？另一位读者知道编号，是否也能打开它？这一章用同一组问题串起两个应用。第一个是能独立运行的笔记服务，展示旧库升级。第二个是配套的完整文档柜，沿着上传、查询、统计和删除看数据怎样变化。容器和代理放在最后供部署时查阅。

## 先接一张需求单

客服提交一条笔记，服务重启后还要能读到。不同读者不能互相查看。第一版只填标题和正文，第二版要增加可选的资料来源，旧笔记要继续能读。

独立版只有 `web/f20_documents.py` 一个运行文件，使用 Python 3.12、FastAPI 0.139.2、Pydantic 2.14.4、SQLAlchemy 2.0.59 与测试客户端。PyCharm 可以复用[本篇环境](./request)，不依赖后面的 `shelf` 包。

笔记服务沿用[第 09 章](./routers)的 `X-Reader`，另外加两条约束。创建时除了标题还要提交 `body`，读者只接受 `alice` 与 `bob`。调用者可以自己填这个头，仅用于本机模拟。完整文档柜在下半章改用 Bearer 教学令牌。

| 输入与状态 | 实际结果 |
|---|---|
| Alice 发 `POST /documents`，正文 `{"title":"A","body":"B"}` | 201，拿到整数编号 |
| 关闭应用，重开同一文件，以 Alice 查询这个编号 | 200，得到正文 B，响应中没有 owner |
| Bob 读取 Alice 的编号，Alice 读取不存在的编号 | 两次都是 404 |
| 传入的教学身份为 guest | 403 |
| 空白标题、伪造 owner、路径编号 bad | 分别得到 422 |
| 给旧库增加可选来源 | 旧行读出 null，新行的来源重开后仍在 |

## 一次请求穿过哪些检查

创建和查询共用一个数据库文件。`create_app(path)` 把文件位置交给引擎，`lifespan` 是应用启动和关闭时调用的异步上下文管理器。`yield` 之前准备表，期间接收请求，结束时由 `finally` 释放引擎。

1. **输入。** `Draft` 接收标题和正文，空串和全空格都要失败。拒绝额外字段，否则有人可能从正文传入 `owner`。标题做非空检查，正文中有意义的换行要保留。
2. **身份。** 将 `x_reader` 绑定到 `X-Reader`。只有依赖可以决定 SQL 的 `owner`。漏传必填头时 FastAPI 校验返回 422，传了未允许的身份走 403。
3. **数据。** `INSERT` 提交后才返回 201。查询把编号和所有者写进同一条 SQL。查无记录时返回 404，让读者无法从状态码区分“别人的记录”和“编号不存在”。

## 旧记录如何得到新字段

第一版的 `notes` 表有 `id`、`owner`、`title`、`body` 四列。新版本允许填写 `"source":"手册"`。Python 模型里的 `source: str | None = None` 解决了旧客户端不传来源时的校验问题。数据库里还没有这一列，单独修改建表语句时，`CREATE TABLE IF NOT EXISTS` 会跳过已经存在的旧表。

启动时，`inspect(db).get_columns("notes")` 读出真实列名，只有缺列才执行 `ALTER TABLE`。旧行没有来源，读取为 `None`，通过 HTTP 表达成 JSON 的 `null`。`result.lastrowid` 取得这次插入生成的编号，查询再用编号和所有者一起定位。

::: details 完整单文件程序 · 创建、重开 SQLite、换身份查询

`TemporaryDirectory` 的作用域覆盖两次启动，第二次使用同一路径。`@field_validator` 检查标题与正文是否只有空白，检查后仍然返回原值，保留正文换行。`@asynccontextmanager` 的进入和退出顺序与[资源管理](../basics/context)里一致，只是这里使用异步版本。

<<< @/../examples/web/f20_documents.py [web/f20_documents.py]

```text
201 {'id': 1, 'title': 'A', 'body': 'B', 'source': None}
200 B 404
```
:::

第一行记录 Alice 在全新库中的创建结果。第二行是应用重新启动后，Alice 看到正文 B，Bob 查同一编号得到 404。两次打开新版本都能成功，仍然无法证明它能读取**旧版本留下的文件**。

| 用真实旧表验证 | 7 号旧稿 | 新建的笔记 |
| --- | --- | --- |
| 版本一写入 | 所有者 alice，正文“旧正文”，还没有来源列 | 无 |
| 首次运行新版本 | 增加来源列，读到 `source: null` | 写入 `source: "手册"` |
| 关闭再打开 | 检测到列已存在，原记录不变 | 仍读到“手册” |

省掉检测和加列步骤，旧库的查询会引用不存在的字段。每次都加列，第二次启动又会报重复列。示例用单进程 SQLite 展示[增加列](https://www.sqlite.org/lang_altertable.html)。多进程发布时用独立的[版本化迁移](./migrations)，避免多个实例同时改表。

::: details 配套回归测试 · 两条用例分别覆盖新库与旧库

入口为下载工程的 `web/test_documents.py`，导入 `web/f20_documents.py` 的应用工厂和第一版建表语句 `V1`。两条 pytest 用例各自使用独立目录，只有同一条用例内的多次启动共享文件。

<<< @/../examples/web/test_documents.py [web/test_documents.py]

```text
2 passed
```
:::

## 再对照完整文档柜

[下载工程](/workshop.zip)里的完整文档柜由 `shelf` 包实现，使用独立的表和 Bearer 教学身份。这里不接收独立版中的 `source`。文件解析依赖 `python-multipart`，已经列在 `requirements.txt`。两份服务的主要区别是访问身份和存储结构，切换服务后不能混用请求头。

## 用一篇文档读懂整个服务

假设数据库是空的。Alice 用教学令牌 `demo-a` 上传名为 `guide.md` 的文件，内容只有下面三行。

```markdown
# 接口规范

使用 HTTP 传输 JSON。接口查询支持分页。
```

服务从第一行提取标题，正文保存整份解码后的文本，包含标题行。文件首行没有 `# ` 标记时会用去掉后缀的文件名，例如 `guide.md` 得到 `guide`。这与第一篇要求标题标记的简化解析规则不同。顺着同一个编号看后续请求，示例用 1 表示新生成的编号。

| 操作 | HTTP 结果 | 为什么 |
|---|---|---|
| Alice 上传 | 201，编号 1 | 身份决定所有者，事务提交一条记录 |
| Alice 搜索“分页” | 200，`[{"id":1,"title":"接口规范"}]` | 正文命中，只返回列表字段 |
| Alice 下载 1 | 200，返回上面的原文 | 下载读取完整内容 |
| Bob 用 `demo-b` 读 1 | 404 | 记录存在，但不在 Bob 的可见范围内 |
| Alice 删除 1 | 204，空响应体 | 删除事务完成 |
| Alice 再读 1 | 404 | 记录已删除 |

两个 404 现象相同，数据库中的状态却不同。在 Bob 查询之后、Alice 删除之前，Alice 仍然能读到文档。删除提交后，两个人都读不到。

::: details 查看一次完整的验证输出
```text
上传 {'id': 1, 'title': '接口规范', 'body': '# 接口规范\n\n使用 HTTP 传输 JSON。接口查询支持分页。\n'}
检索 [{'id': 1, 'title': '接口规范'}]
另一位读者 404
删除后 404
```

`verify_service.py` 对下载内容和删除状态码使用了断言，这两步成功时没有额外打印。临时库每次从空表开始，持久化数据库的下一条编号未必是 1。上面是 LF 文件的结果，Windows 上的文件如果用 CRLF，正文里的换行会显示为 `\r\n`。
:::

## 在 PyCharm 选择运行方式

| 入口 | 连接到哪里 | 运行后的结果 |
| --- | --- | --- |
| `verify_service.py` | `TestClient` 和临时数据库 | 自动走完上表的路径，进程结束后清理样本 |
| `main.py` | [本机文档柜](http://127.0.0.1:8000/docs)，默认使用 `data/shelf.sqlite3` | 服务持续运行，重启后保留文档 |
| `tests/test_shelf.py` | pytest 夹具创建的独立库 | 覆盖成功、错误、权限和重启后的数据 |

这三个入口都以包含 `pyproject.toml` 的工程根目录为项目。独立程序用 **Run**，测试文件用 **Run pytest**。文档页的 **Authorize** 输入框只接收演示令牌 `demo-a`，页面会补上 Bearer 前缀。教学身份只适用于本机合成数据。若[启动章节的服务器](./launch)仍在监听 8000，同一端口不能再启动第二个进程。

## 接口和对应结果

| 入口 | 请求参数示例 | 正常结果 |
|---|---|---|
| `GET /health` | 无 | 200，ready 为 true |
| `POST /documents/upload` | 选择 `basics/data/guide.md` | 201，记下返回的 id |
| `GET /documents` | limit 填 10，offset 填 0 | 列表只含编号与标题 |
| `GET /documents/stats` | 不带查询参数 | 只统计当前用户的文档 |
| `GET /documents/{doc_id}` | 上传时的编号 | 200，含正文 |
| `POST /documents/search` | 见下方 JSON | 返回包含“分页”的文档 |
| `GET /documents/{doc_id}/download` | 同一编号 | 下载 UTF-8 文本 |
| `DELETE /documents/{doc_id}` | 切换身份验证后删除自己的测试记录 | 204，无响应体 |

```json
{"query": "分页", "title_only": false, "limit": 10}
```

`title_only=false` 时“分页”能命中正文，`true` 时只查标题，结果为空。教学令牌 `demo-b` 对这个编号的查询返回 404。服务也接受 `POST /documents` 直接提交 `{"title":"发布说明","body":"支持标签筛选"}`。

## 应用里的几个文件怎样配合

`main.py` 选择数据库，`shelf/app.py` 负责启动和关闭。`access.py` 把请求头转换为用户，`models.py` 规定可传入和可返回的字段，`database.py` 描述表与会话。下面按文件分组展示，真正处理请求的 `routes.py` 在紧接着的折叠栏里。

::: code-group
<<< @/../examples/main.py [main.py]

<<< @/../examples/shelf/app.py [shelf/app.py]

<<< @/../examples/shelf/access.py [shelf/access.py]

<<< @/../examples/shelf/models.py [shelf/models.py]

<<< @/../examples/shelf/database.py [shelf/database.py]
:::

`main.py` 通过工厂创建应用。`lifespan` 在服务启动时初始化数据库引擎和表，退出时释放连接。默认文件位于工程内 `data/shelf.sqlite3`，也可以在 PyCharm 运行配置里设置 `SHELF_DATABASE`。测试传入临时路径，练习数据与测试数据互相隔离。

上传会依次取得 `current_user` 对应的用户和 `get_session` 对应的会话。`store` 写入时先 `flush` 取得编号，再构造响应模型，事务提交成功才把结果交给外层。`search` 也按当前用户限制查询范围。

::: details 展开完整路由和事务实现
<<< @/../examples/shelf/routes.py [shelf/routes.py]
:::

## 自动验证与限制

`tests/test_shelf.py` 还覆盖特殊字符、空白查询、上传上限、越权删除与重新打开数据库。当前查询是 SQL 子串匹配，尚无语义召回。样本限制为 64 KiB，下载的是解码后的文本。Redis、SSE 和后台任务分别在独立脚本里展示，启动这个服务只需要 Python 依赖。

::: details 展开可单独运行的流程验证
<<< @/../examples/verify_service.py [verify_service.py]
:::

### 同一段文字，为什么下载比对会失败

文件字节可能以 UTF-8 的 BOM 开头，用 `\r\n` 换行。服务按 `utf-8-sig` 解码，去掉开头的 BOM，保留换行。默认文本模式读取时，[Python 可能会把换行统一成 LF](https://docs.python.org/3.12/library/io.html#io.TextIOWrapper)。如果验证脚本一边按字节上传，另一边用 `read_text()` 做基准，就会拿两个不同的字符串比较。

`tests/test_shelf.py` 中的 `test_download_after_reopen` 重开数据库后直接比较字节。文件没有标题标记，标题取 `guide`。下载时首个字应为“第”，两个换行仍是 CRLF，正文前没有 BOM。

<<< @/../examples/tests/test_shelf.py#crlf [tests/test_shelf.py · 上传后重开]

若业务要求连 BOM 也原样保留，存储就必须保留原始字节和必要的文件元信息。现有文档柜承诺的是解码后的文本。

## GET /documents/stats 如何避免统计到别人名下

这个固定路由排在 `/{doc_id}` 之前，避免把 `stats` 当成编号。`func.count()` 委托数据库直接计数。`select_from(Document)` 指定统计哪张表，`where` 限定当前用户，`scalar_one()` 读取唯一一行中的计数。下面是实际路由节选，`User` 和 `Database` 复用详情接口的两个依赖。

<<< @/../examples/shelf/routes.py#stats [shelf/routes.py]

| 时刻 | Alice 查询 | Bob 查询 |
| --- | --- | --- |
| 新库开始 | `{"total":0}` | `{"total":0}` |
| Alice 保存 A | `{"total":1}` | `{"total":0}` |
| Alice 删除 A | `{"total":0}` | `{"total":0}` |

::: details 同一份临时库中的统计回归

测试夹具 `client` 默认携带 Alice 的请求头，`BOB` 只覆盖那一次查询。没有身份时则在认证依赖返回 401。

<<< @/../examples/tests/test_shelf.py#stats [tests/test_shelf.py]
:::

## 可选实验 · 在 Docker 中运行

容器把 Python 环境与应用文件一起打包成镜像。镜像可以重复启动，文档数据则要保存在容器替换后仍可使用的卷里。下面的 `Dockerfile` 描述课程文档柜使用的基础环境、依赖和入口。阅读本章不需要 Docker。

<<< @/../examples/Dockerfile [Dockerfile]

在 PyCharm 的 Settings → Docker 连接本机引擎。打开 Dockerfile，使用左侧运行图标创建 Dockerfile 配置，构建上下文选择工程根目录，镜像名填 `shelf-lab:local`。将容器 8000 映射到宿主机 `127.0.0.1:8001`，挂载命名卷 `shelf-data` 到 `/data`。运行后访问 [容器接口](http://127.0.0.1:8001/docs)。没有 Docker 插件时，可以保留前面的 PyCharm 运行方式。

首次构建需要下载基础镜像和依赖。验证持久化时先新建一条记录，停止容器，再使用**同一个数据卷**启动。若记录消失，检查卷名、挂载位置和 `SHELF_DATABASE` 是否一致。

::: details 搜索“分页”得到空列表，怎么判断是数据丢失、搜索范围还是身份问题？
先用上传时的身份和返回编号读详情。若能读到原文并包含“分页”，再核对 `title_only`，它为真时只查标题。若详情也是 404，再检查当前身份、数据库路径和删除记录。验证脚本的临时库与手动启动服务的文件库彼此独立。
:::

## 从单进程到可平滑重启的服务

`shelf/app.py` 的 `Base.metadata.create_all(engine)` 准备表，`yield` 期间应用接收请求，退出时 `engine.dispose()` 释放引擎持有的空闲连接。已经借出的连接仍需由每个请求正确归还。

本项目的 `/health` 固定返回 `{"ready":true}`，只能证明应用此刻能回答请求。部署时可按不同目的拆开检查。

- 存活检查只问进程能否响应。共享数据库短暂故障时，避免所有实例一起重启。
- 就绪检查决定是否接收新流量。启动尚未完成、准备下线，或必要依赖在短超时内不可用时，返回 503。不要每次探测都调用计费模型。
- 多 worker 各自运行生命周期，拥有独立内存、缓存和连接池。四个进程各允许 5 条常驻连接、2 条溢出连接，单副本峰值就可能达到 28 条。迁移安排为一次独立操作，避免让每个进程争相改表。

## 可选实验 · 经代理后为什么一口气收到整段回答

下面是给 [流式实验](./sse) 的 Nginx 片段，只在上游确实提供 `/events` 时使用。文档柜本身没有这个路由。将其置于对应 `server` 内，地址按上游实际监听配置。

```nginx
location /events {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_buffering off;
    proxy_read_timeout 75s;
}
```

[关闭响应缓冲](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_buffering) 后还要在真实客户端比较直连和经代理的首帧、末帧时间。读超时约束相邻两次上游读取间隔，长时间静默需要心跳。这里的 75 秒仅为示例。

::: details 滚动升级时有一条 SSE 还没发完，如何安排关闭顺序？
先撤就绪、等待流量切走，再发终止信号，给已有请求和后台任务留出收尾时间。根据业务设置 [Uvicorn 优雅关闭超时](https://uvicorn.dev/settings/)，给外层进程管理器留出更长的退出窗口。无限流不能假设一定等得完，准备好断线重连、事件回放和取消清理。用一条正在输出的请求验证，观察最后收到的事件编号、重连是否重复、连接是否归还。
:::

## 从关键词查询到模型回答

当前搜索只能判断原文是否包含某个词。“最多可以一次查几条”和“分页上限”可能表达同一件事，却没有相同的连续字符串。即便找到了匹配段落，回答时还要区分原文明确说过什么、哪些结论缺少依据。下一篇从[大模型应用的输入与输出](../llm/architecture)开始。

延伸阅读 · [应用生命周期](https://fastapi.tiangolo.com/advanced/events/) · [FastAPI 容器化](https://fastapi.tiangolo.com/deployment/docker/)
