# 完整服务与 Docker 部署

这一章分三段。先在 PyCharm 空目录写一个只有创建和查询的服务，自己改一次表结构。再对照完整文档柜，检查上传、搜索、下载、删除。最后有 Docker 和代理选修。前两段有 Python 3.12 就能完成，无需容器。

## 先接一张需求单

客服提交一条笔记，服务重启后还要能读到。不同读者不能互相查看。第一版只填标题和正文，第二版要增加可选的资料来源，旧笔记要继续能读。

在 PyCharm 新建项目，选择 Python 3.12。在解释器的 Python Packages 中安装 `fastapi==0.139.2`、`pydantic==2.14.4`、`sqlalchemy==2.0.59`、`httpx==0.28.1`、`httpx2==2.18.1` 和 `pytest==9.2.0`，已有课程环境可以直接复用。新建 `f20_documents.py`，不导入 `shelf`。测试文件放在同一目录。

本练习沿用[第 09 章](./routers)的 `X-Reader`，另外加两条约束。创建时除了标题还要提交 `body`，读者只接受 `alice` 与 `bob`。调用者可以自己填这个头，仅用于本地练习。完整文档柜在下半章改用 Bearer 教学令牌。

| 先写下这些验收条件 | 预期 |
|---|---|
| Alice 发 `POST /documents`，正文 `{"title":"A","body":"B"}` | 201，拿到整数编号 |
| 关闭应用，重开同一文件，以 Alice 查询这个编号 | 200，得到正文 B，响应中没有 owner |
| Bob 读取 Alice 的编号，Alice 读取不存在的编号 | 两次都是 404 |
| 已传入的练习身份为 guest | 403 |
| 空白标题、伪造 owner、路径编号 bad | 分别得到 422 |
| 给旧库增加可选来源 | 旧行读出 null，新行的来源重开后仍在 |

### 第一步　先写会失败的测试

在 `test_documents.py` 写下两次 `with TestClient(create_app(path))`，中间只保留 `path` 和返回的编号。此时还没有工厂，运行测试出现导入错误符合预期。先建一个返回空 `FastAPI()` 的工厂，观察失败变成 404。接着实现创建，再实现查询。用第一处失败决定接下来写哪一小步。

::: details 参考测试 · 在独立目录运行
```python
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, text
from f20_documents import create_app

ALICE = {"X-Reader": "alice"}
BOB = {"X-Reader": "bob"}
```

<<< @/../examples/web/test_documents.py#contract [test_documents.py · 追加第一个测试]

这里只用到内存里的 HTTP 客户端和临时文件，不会监听端口。若用下载包，直接在 PyCharm 右键 `web/test_documents.py` 运行。包内按项目根目录从 `web.f20_documents` 导入。
:::

### 第二步　画出一次请求穿过的三道检查

1. **输入。** `Draft` 接收标题和正文，空串和全空格都要失败。拒绝额外字段，否则有人可能从正文传入 `owner`。标题做非空检查，正文中有意义的换行要保留。
2. **身份。** 将 `x_reader` 绑定到 `X-Reader`。只有依赖可以决定 SQL 的 `owner`。漏传必填头时 FastAPI 校验返回 422，传了未允许的身份走 403。
3. **数据。** `INSERT` 提交后才返回 201。查询把编号和所有者写进同一条 SQL。查无记录时返回 404，让读者无法从状态码区分“别人的记录”和“编号不存在”。

先只做第一版。`notes` 建 `id、owner、title、body` 四列，`id` 为整数主键。用 `engine.begin()` 包住插入，取回 `result.lastrowid`。用 `engine.connect()` 做查询，记住两次应用启动只能共享数据库文件，不能共享 Python 字典。

::: details 卡住时先看最小 SQL，暂时不展开完整服务
```sql
INSERT INTO notes(owner, title, body) VALUES (:owner, :title, :body)
```

```sql
SELECT id, title, body FROM notes WHERE id=:key AND owner=:owner
```

用 `db.execute(text(sql), params)` 传参数字典。冒号后面的名字对应字典键。查询结果调用 `.mappings().one_or_none()`，没有记录会得到 `None`，命中时用 `dict(row)` 转成响应。若去掉 `AND owner=:owner`，第二位读者将能看到第一位的正文，回到上一步看哪条测试先失败。

需要借用下方参考代码时，第一版只去掉三处涉及来源的内容。删掉 `Draft.source` 那一行，将 `prepare` 函数体保留到 `db.execute(text(V1))` 为止，将创建和查询改成上面这两条 SQL。其余工厂、依赖和测试保持不变。此时第一条测试应能独立通过。
:::

### 第三步　拿一条旧数据检验新需求

产品希望新建时可以填 `"source":"手册"`。先在 Python 模型加 `source: str | None = None`。这一步只解决入参缺失。若在 SQL 里直接查 `source`，旧表还没有这一列，即便你已经修改了建表语句，`CREATE TABLE IF NOT EXISTS` 也会跳过那张旧表。

迁移前在旧表写入编号 7、所有者 alice、标题“旧稿”、正文“旧正文”。然后按以下顺序调试。第一次启动检查列并补一列可空的 `TEXT`，查 7 时应读到 `None`。再写入带来源的新记录，关闭应用。第二次启动应跳过加列，两个编号仍能读到各自的来源。整个过程禁止删表重建。

::: details 独立应用参考解 · 把以下四段依次放进 f20_documents.py
<<< @/../examples/web/f20_documents.py#inputs [1 · 输入和身份]

<<< @/../examples/web/f20_documents.py#schema [2 · 旧表和升级]

<<< @/../examples/web/f20_documents.py#routes [3 · 工厂和两个接口]

<<< @/../examples/web/f20_documents.py#run [4 · 直接运行]

```text
201 {'id': 1, 'title': 'A', 'body': 'B', 'source': None}
200 B 404
```

第一行来自创建，第二行来自另一个应用实例，最后一个数字是 Bob 的查询结果。临时目录作用域跨越两次 `with`，整个脚本退出才删除。这条运行路径创建的是新库，真正的旧库升级要运行下面的测试。

`inspect(db).get_columns("notes")` 读实际表结构，`ALTER TABLE` 只在缺列时执行。这里使用单进程、单次启动的 SQLite 教学环境演示[增加列](https://www.sqlite.org/lang_altertable.html)。多进程部署时单独执行[版本化迁移](./migrations)，避免多个实例同时检查并改表。
:::

::: details 旧库回归测试 · 在前一个测试文件里追加
```python
from f20_documents import V1
```

<<< @/../examples/web/test_documents.py#migration [test_documents.py · 旧行与新行]

右键运行两个测试，应有 `2 passed`。把 `if "source" not in names` 改成每次加列，第二次启动就会报重复列。把整个加列分支删掉，读旧库会报缺列。先在副本重现一次，再恢复判断。
:::

## 再对照完整文档柜

这里切回[下载工程](/workshop.zip)，安装根目录的 `requirements.txt`，其中包含文件上传需要的 `python-multipart`。两套服务各用自己的表。练习版的 `source` 不属于文档柜接口，向后者提交这个字段会被拒绝。比较时先对照身份和事务，再看它怎样在同一份数据上增加列表、上传、关键字检索、下载与删除。

## 用一篇文档读懂整个服务

假设数据库是空的。Alice 用教学令牌 `demo-a` 上传名为 `guide.md` 的文件，内容只有下面三行。

```markdown
# 接口规范

使用 HTTP 传输 JSON。接口查询支持分页。
```

服务从第一行提取标题，正文保存整份解码后的文本，包含标题行。文件首行没有 `# ` 标记时会用去掉后缀的文件名，例如 `guide.md` 得到 `guide`。这与第一篇要求标题标记的规则入库练习约定不同。顺着同一个编号看后续请求，示例用 1 表示新生成的编号。

| 操作 | HTTP 结果 | 为什么 |
|---|---|---|
| Alice 上传 | 201，编号 1 | 身份决定所有者，事务提交一条记录 |
| Alice 搜索“分页” | 200，`[{"id":1,"title":"接口规范"}]` | 正文命中，只返回列表字段 |
| Alice 下载 1 | 200，返回上面的原文 | 下载读取完整内容 |
| Bob 用 `demo-b` 读 1 | 404 | 记录存在，但不在 Bob 的可见范围内 |
| Alice 删除 1 | 204，空响应体 | 删除事务完成 |
| Alice 再读 1 | 404 | 记录已删除 |

两个 404 现象相同，数据库中的状态却不同。可以在 Bob 查询之后、Alice 删除之前再让 Alice 读取一次，那一次应该仍然成功。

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

1. [下载课程工程](/workshop.zip)，解压。PyCharm 打开含 `main.py`、`pyproject.toml` 的目录，按[环境配置](../engineering/environment)使用 Python 3.12 并安装 `requirements.txt`。
2. 右键 `verify_service.py` → **Run**。它在临时库中自动完成上传、检索、下载、换身份读取和删除，最后两行都应为 404。这个验证流程只处理自己的样本，适合反复做。
3. 想要保留新建文档，右键根目录 `main.py` → **Run**，打开 [本机文档柜接口](http://127.0.0.1:8000/docs)。如果 8000 被占用，先停掉[启动与调试](./launch)中的服务。
4. 点击 **Authorize**，在 HTTPBearer 输入框只填 `demo-a`。浏览器会补 Bearer 前缀。此处固定令牌仅用于本机练习。正式接入业务系统时要替换 `shelf/access.py` 中的示例身份。

## 按接口顺序验收

| 入口 | 在 Try it out 中填写 | 正常结果 |
|---|---|---|
| `GET /health` | 无 | 200，ready 为 true |
| `POST /documents/upload` | 选择 `basics/data/guide.md` | 201，记下返回的 id |
| `GET /documents` | limit 填 10，offset 填 0 | 列表只含编号与标题 |
| `GET /documents/{doc_id}` | 上一步的编号 | 200，含正文 |
| `POST /documents/search` | 见下方 JSON | 返回包含“分页”的文档 |
| `GET /documents/{doc_id}/download` | 同一编号 | 下载 UTF-8 文本 |
| `DELETE /documents/{doc_id}` | 切换身份验证后删除自己的测试记录 | 204，无响应体 |

```json
{"query": "分页", "title_only": false, "limit": 10}
```

将 `title_only` 改成 true，上传的样本应从结果消失。点击 Authorize → Logout，换成 `demo-b`，查询 A 的文档编号应收到 404。切回 `demo-a` 再删除。服务也接受 `POST /documents` 直接提交 `{"title":"发布说明","body":"支持标签筛选"}`。

## 从断点理解整个应用

::: code-group
<<< @/../examples/main.py [main.py]

<<< @/../examples/shelf/app.py [shelf/app.py]

<<< @/../examples/shelf/access.py [shelf/access.py]

<<< @/../examples/shelf/models.py [shelf/models.py]

<<< @/../examples/shelf/database.py [shelf/database.py]
:::

`main.py` 通过工厂创建应用。`lifespan` 在服务启动时初始化数据库引擎和表，退出时释放连接。默认文件位于工程内 `data/shelf.sqlite3`，也可以在 PyCharm 运行配置里设置 `SHELF_DATABASE`。测试传入临时路径，练习数据与测试数据互相隔离。

在 `current_user`、`get_session`、`store` 和 `search` 各设一个断点，先上传，再发一次搜索请求。注意所有者来自认证依赖，写入时先 flush 取得编号，再构造响应模型，事务提交成功才把结果交给外层。

::: details 展开完整路由和事务实现
<<< @/../examples/shelf/routes.py [shelf/routes.py]
:::

## 自动验证与限制

右键 `tests/test_shelf.py` → **Run pytest**。测试还覆盖特殊字符、空白查询、上传上限、越权删除与重新打开数据库。当前查询是 SQL 子串匹配，尚无语义召回。样本限制为 64 KiB，下载的是解码后的文本。Redis、SSE 和后台任务分别在独立实验里练习，启动这个服务只需要 Python 依赖。

::: details 展开可单独运行的流程验证
<<< @/../examples/verify_service.py [verify_service.py]
:::

### 同一段文字，为什么下载比对会失败

文件字节可能以 UTF-8 的 BOM 开头，用 `\r\n` 换行。服务按 `utf-8-sig` 解码，去掉开头的 BOM，保留换行。默认文本模式读取时，[Python 可能会把换行统一成 LF](https://docs.python.org/3.12/library/io.html#io.TextIOWrapper)。如果验证脚本一边按字节上传，另一边用 `read_text()` 做基准，就会拿两个不同的字符串比较。

在 PyCharm 运行 `tests/test_shelf.py` 的 `test_download_after_reopen`。不打开程序也可以逐行核对。文件没有标题标记，标题取 `guide`。下载时首个字应为“第”，两个换行仍是 CRLF，正文前没有 BOM。

<<< @/../examples/tests/test_shelf.py#crlf [tests/test_shelf.py · 上传后重开]

若业务要求连 BOM 也原样保留，存储就必须保留原始字节和必要的文件元信息。现有文档柜承诺的是解码后的文本。完成这里的回归后，可以先做页末的统计题，部署相关部分按环境选做。

## 可选实验 · 在 Docker 中运行

本地 PyCharm 验收完成后再做。需要已安装且启动的 Docker 引擎和支持 Docker 的 IDE 配置。工程提供了下面的镜像定义。

<<< @/../examples/Dockerfile [Dockerfile]

在 PyCharm 的 Settings → Docker 连接本机引擎。打开 Dockerfile，使用左侧运行图标创建 Dockerfile 配置，构建上下文选择工程根目录，镜像名填 `shelf-lab:local`。将容器 8000 映射到宿主机 `127.0.0.1:8001`，挂载命名卷 `shelf-data` 到 `/data`。运行后访问 [容器接口](http://127.0.0.1:8001/docs)。没有 Docker 插件时，可以保留前面的 PyCharm 运行方式。

首次构建需要下载基础镜像和依赖。验证持久化时先新建一条记录，停止容器，再使用**同一个数据卷**启动。若记录消失，检查卷名、挂载位置和 `SHELF_DATABASE` 是否一致。

::: details 自测 · 搜索“分页”得到空列表，怎么判断是数据丢失、搜索范围还是身份问题？
先用上传时的身份和返回编号读详情。若能读到原文并包含“分页”，再核对 `title_only`，它为真时只查标题。若详情也是 404，再检查当前身份、数据库路径和删除记录。验证脚本的临时库与手动启动服务的文件库彼此独立。
:::

## 可选实验 · 从单进程练习到可平滑重启的服务

打开 `shelf/app.py`，在 `Base.metadata.create_all(engine)`、`yield` 和 `engine.dispose()` 处打断点，调试 `verify_service.py`。启动先准备目录和引擎，进入 `yield` 后才服务请求，退出时释放引擎持有的空闲连接。借出的连接仍需由每个请求正确归还。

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

## 自己动手

建议先在 PyCharm 运行 `verify_service.py` 核对上面的输出，再在自己的练习副本里加接口。用测试夹具的临时库验收，避免旧记录影响计数。

独立增加一个只读的 `GET /documents/stats`，返回当前用户的文档数量。先用 Alice 创建一篇文档，再确认 Bob 看到 0。把固定路由放在 `/{doc_id}` 之前。

::: details 展开参考解法与验收结果
在 `shelf/routes.py` 导入 `from sqlalchemy import func`，在动态路由前加入以下代码。

```python
@router.get("/stats")
def stats(owner: User, session: Database):
    statement = select(func.count()).select_from(Document).where(Document.owner == owner)
    return {"total": session.scalar(statement)}
```

在 `tests/test_shelf.py` 加入测试，复用临时库夹具。

```python
def test_stats(client):
    client.post("/documents", json={"title": "A", "body": "B"})
    assert client.get("/documents/stats").json() == {"total": 1}
    assert client.get("/documents/stats", headers=BOB).json() == {"total": 0}
```

能够自己实现、定位 422 路由冲突并让测试通过，下一步就可以将文档查询函数作为 Agent 的只读检索工具。
:::

延伸阅读 · [应用生命周期](https://fastapi.tiangolo.com/advanced/events/) · [FastAPI 容器化](https://fastapi.tiangolo.com/deployment/docker/)
