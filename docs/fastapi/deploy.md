# 完整服务与 Docker 部署

现在把各章的知识放回一个可以真正运行的服务。它支持新建、列表、上传、关键字检索、下载与删除，通过两个教学身份隔离数据。使用文件型 SQLite，重启后仍能读到自己写入的记录。

## 先走一遍完整流程

1. [下载课程工程](/workshop.zip)，解压。PyCharm 打开含 `main.py`、`pyproject.toml` 的目录，按[环境配置](../engineering/environment)使用 Python 3.12 并安装 `requirements.txt`。
2. 右键 `verify_service.py` → **Run**。它在临时库中自动完成上传、检索、下载、换身份读取和删除，最后两行都应为 404。这个验证流程只处理自己的样本，适合反复做。
3. 想要保留新建文档，右键根目录 `main.py` → **Run**，打开 [本机文档柜接口](http://127.0.0.1:8000/docs)。如果 8000 被占用，先停掉第 2 章的服务。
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

在 `current_user`、`get_session`、`store` 和 `search` 各设一个断点，再执行一次上传。注意所有者来自认证依赖，写入时先 flush 取得编号，再构造响应模型，事务提交成功才把结果交给外层。

::: details 展开完整路由和事务实现
<<< @/../examples/shelf/routes.py [shelf/routes.py]
:::

## 自动验证与限制

右键 `tests/test_shelf.py` → **Run pytest**。测试还覆盖特殊字符、空白查询、上传上限、越权删除与重新打开数据库。当前查询是 SQL 子串匹配，尚无语义召回。样本限制为 64 KiB，下载的是解码后的文本。Redis、SSE 和后台任务分别在独立实验里练习，启动这个服务只需要 Python 依赖。

::: details 展开可单独运行的流程验证
<<< @/../examples/verify_service.py [verify_service.py]
:::

## 可选实验 · 在 Docker 中运行

本地 PyCharm 验收完成后再做。需要已安装且启动的 Docker 引擎和支持 Docker 的 IDE 配置。工程提供了下面的镜像定义。

<<< @/../examples/Dockerfile [Dockerfile]

在 PyCharm 的 Settings → Docker 连接本机引擎。打开 Dockerfile，使用左侧运行图标创建 Dockerfile 配置，构建上下文选择工程根目录，镜像名填 `shelf-lab:local`。将容器 8000 映射到宿主机 `127.0.0.1:8001`，挂载命名卷 `shelf-data` 到 `/data`。运行后访问 [容器接口](http://127.0.0.1:8001/docs)。没有 Docker 插件时，可以保留前面的 PyCharm 运行方式。

首次构建需要下载基础镜像和依赖。验证持久化时先新建一条记录，停止容器，再使用**同一个数据卷**启动。若记录消失，检查卷名、挂载位置和 `SHELF_DATABASE` 是否一致。

## 自己动手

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
