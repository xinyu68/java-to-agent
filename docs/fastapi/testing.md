# 接口测试与依赖替换

接口测试需要稳定地模拟身份和文档来源。用依赖替换隔离外部服务，保留 FastAPI 真实的路由、解析和序列化流程。

## 测试替换的是函数对象

测试客户端直接把请求交给应用，无需启动 Uvicorn，也不会占用 8000 端口。

先看 `documents`，它平常返回空字典。`Depends(documents)` 表示每次请求通过这个函数拿数据。测试想让 7 号文档存在，可以在 `app.dependency_overrides` 里用原函数作键，用替身函数作值。`lambda: {7: "测试手册"}` 表示一个不需要参数、被调用时才返回测试数据的函数。

下面是[pytest](../engineering/pytest) 文件，PyCharm 使用 **Run pytest** 运行。`@pytest.fixture` 声明测试之前和之后的准备、清理操作。`@pytest.mark.parametrize` 为同一个函数提供多对输入与期望状态。

<<< @/../examples/web/test_f19_api.py [web/test_f19_api.py]

```text
3 passed
```

字典 `app.dependency_overrides` 的键必须是传给 `Depends` 的同一个函数对象。替换函数可以有自己的参数，本例直接返回测试数据。夹具的 `yield` 把客户端借给测试，`finally` 保证即使断言失败也能恢复现场。

## 一个夹具，三条请求

正常的 `documents()` 每次返回空字典。测试期间，依赖被临时替换成只包含 7 号文档的字典。每一行都在自己的夹具周期内执行。

| 请求 | 处理函数能拿到什么 | 验证结果 |
|---|---|---|
| `GET /documents/7` | 编号 7，数据中有它 | 200，`{"title":"测试手册"}` |
| `GET /documents/8` | 编号 8，数据中没有它 | 404 |
| `GET /documents/bad` | 编号解析失败，处理函数未执行 | 422 |

运行这个文件应看到 `3 passed`。后两项都返回了错误状态，但状态正好符合预期。若只删掉依赖替换那一行，第一项会得到 404，另两项仍会通过。

## 看一次失败断言怎样缩小排查范围

设想测试写了“HTTP 200 就显示完成”。[四条预览路径](./sse)中的 `pause` 会让这项测试通过，页面却只拿到第一条事件。把应用层的记录也作为判断条件，就能区分两种 200。

```python [配套工程 · web/f11_boundary.py 的调用方]
import asyncio
from web.f11_boundary import request

async def inspect():
    for mode in ["pause", "normal"]:
        status, marks = await request(2, mode)
        print(status, "done" in marks, marks[-1])

asyncio.run(inspect())
```

```text
200 False closed
200 True closed
```

在 PyCharm 看同一轮请求时，先看 `limit`，确认 2 已经通过校验。再看 `status`，它在响应开始时就已确定。最后看 `marks`，第一处差异出现在 `count` 后面。若两条记录都没有 `closed`，再去检查清理逻辑。这个判断顺序也适用于只有日志、无法挂断点的场合。

## 应该在哪一层测什么

| 层次 | 典型用例 | 看什么 |
|---|---|---|
| 纯函数 | 标题清理、字段映射 | 输入输出和异常 |
| 接口层 | 路径编号非法、无权限 | 状态码和 JSON 字段 |
| 数据库集成 | 第二次写入冲突 | 事务有没有完整回滚 |
| 完整流程 | 上传 → 检索 → 下载 → 删除 | 多步之间的数据一致性 |

在 PyCharm 里选择项目根目录运行 pytest，默认会收集 `tests`、`engineering` 和 `web` 中的用例。仅运行本章文件时是 3 条，整套课程用例数会随版本变化。最终工程另有一组只使用临时数据库的接口测试，见下一章。

::: details 把替换字典的键写成字符串 "documents"，哪条测试最先暴露问题？
7 号文档的用例。框架按依赖函数对象查找替换项，字符串键不会命中，实际取得空字典，成功请求变成 404。只测两个失败场景就可能漏掉这个错误。
:::

## 测并发、生命周期与数据库隔离

想在一次测试中同时发出两个请求，可以用 HTTPX 的 `ASGITransport`。在 `web/f11_overlap.py` 这个并发示例里，客户端和应用在同一事件循环中运行。

<<< @/../examples/web/f11_overlap.py#client [web/f11_overlap.py]

[HTTPX 的 ASGI 传输](https://www.python-httpx.org/advanced/transports/#asgi-startup-and-shutdown) 不会自动触发启动和关闭。示例显式进入这个应用自己的生命周期，路由检查 `ready`，退出后再检查资源状态。这里直接使用当前框架的路由生命周期上下文，适合本例的简单应用。独立脚本由 `asyncio.run` 启动。若用异步测试函数，则直接 `await probe()`，避免在已有循环里再建循环。

`web/test_fastapi_depth.py` 一组接口测试还分别检查了以下边界。

| 实验 | 如何隔离 | 仅测 200 会漏掉什么 |
|---|---|---|
| `f04_contract` | 每次创建测试客户端 | 返回额外字段、OpenAPI 模型变动 |
| `f14_pool` | 每次用临时目录建新库 | 失败后第一次写入是否还在 |
| `f18_retry` | 同一用例重开同一文件 | 重启后丢任务、重复写回执 |

## 从“能读到样本”走到“写完关掉还能读”

给预置字典加上 `7: "测试手册"`，测试立刻变绿。假如创建文档的接口忘记提交事务，这三条用例还会全部通过。要让这个错误暴露出来，测试必须自己产生数据，并在新的应用实例里读取。

先看任务，不打开现成测试。目标服务由 `create_app(path)` 创建。`path` 指定 SQLite 文件。用 `with TestClient(...)` 进出上下文时，[启动和关闭逻辑](https://fastapi.tiangolo.com/advanced/testing-events/)才会成对执行。这里用两次启动模拟应用重开，不模拟机器掉电。

| 步骤 | 操作 | 应当留下的证据 |
|---|---|---|
| 第一次启动 | Alice 提交 `{"title":"A","body":"B"}` | 201，记下响应里的实际编号 |
| 同一个客户端 | 再提交全空格标题和正文 C | 422，稍后确认没有多写一条 |
| 退出第一个 `with` | 用同一个文件再建应用 | 新引擎，不共享旧应用的内存 |
| Alice 读刚才的编号 | `GET /documents/{编号}` | 200，标题 A，正文 B，不应公开所有者 |
| Bob 读同号，再用 Alice 查列表 | 只换身份，保持编号不动 | Bob 得 404，Alice 的列表恰好一条 |
| 单独的新测试 | 复用新库夹具 | 200，列表为空 |

### 两次启动要不要用同一个路径

下面是配套工程 `tests/test_shelf.py` 中的两条用例。`create_app` 来自 `shelf.app`，它根据传入路径构建应用。`ALICE` 和 `BOB` 是携带 `demo-a`、`demo-b` 的教学请求头，`client` 夹具默认使用 Alice 的身份和一份空库。

`tmp_path` 由 pytest 为每个测试提供。测隔离时让两个用例各拿一个目录，测重启时在一个用例里反复用同一路径。这个区别直接决定你是在查持久化还是在查另一个空库。

::: details 工程中的两条测试 · 同一路径重启和新库隔离
<<< @/../examples/tests/test_shelf.py#reopen [tests/test_shelf.py]

运行这两个函数应有 2 项通过。`key` 来自创建响应。若写死 1，测试碰巧在空库里成立，加一条种子数据就可能读错。列表接口只承诺摘要，正文必须从详情核对。将响应与整个字典比较还会检出多出来的字段。
:::

### 为什么 POST 成功，第二次打开却是 404

第一次用 `persist.sqlite3`，第二次却用了 `another.db`，后一个应用看到的是全新的空库。即使两个请求的身份完全一致，第二次也会查不到记录。这个结果和“事务没提交”很像，可以先对照两次启动的位置。

| 最先看到的现象 | 先看什么 | 如何缩小范围 |
|---|---|---|
| 第一次 POST 就是 422 | `response.json()["detail"]` 中的 `loc` | 核对请求体与字段名，先不查数据库 |
| POST 201，第二次 Alice 读 404 | 两次应用实际收到的文件路径与身份 | 在第一次关闭前再 GET 一次，随后比较同库与新库 |
| Alice 能读，Bob 也读到 B | 请求头和查库语句 | 只换令牌，检查 SQL 是否少了所有者条件 |
| 空白标题 422，列表却有两条 | 第二条记录的内容和生成时机 | 排查失败前已提交的副作用或共享夹具 |

下一章还有一种容易遗漏的情形。若新版本增加 `source`，老版本落过盘的 A 能否读出 `source: null`？只在空库测试新版无法回答，需要先造一条真正的旧记录。

测试的身份、数据来源和依赖覆盖不要在多个并行用例间共享。若覆盖项先前已有值，清理时恢复旧值，避免简单清空整张表。

## 怎么知道测试没有把假数据留给下一个请求

下面把替换前、替换中和清理后放在一次运行里。`pop(documents, None)` 只删除这一个键。这个简化应用事先没有覆盖项。

```python
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

app = FastAPI()


def documents():
    return {}


@app.get("/documents/{key}")
def read(key: int, rows: dict = Depends(documents)):
    if key not in rows:
        raise HTTPException(404)
    return rows[key]


with TestClient(app) as api:
    print(api.get("/documents/7").status_code)
    app.dependency_overrides[documents] = lambda: {7: "测试手册"}
    try:
        print(api.get("/documents/7").status_code)
    finally:
        app.dependency_overrides.pop(documents, None)
    print(api.get("/documents/7").status_code)
```

```text
404
200
404
```

最后一次回到了最初的状态。如果某条测试单独运行正常，排在另一条测试后面就读到意外数据，覆盖字典、共享应用和数据库路径都是值得先查的位置。

延伸阅读 · [依赖覆盖](https://fastapi.tiangolo.com/advanced/testing-dependencies/) · [接口测试](https://fastapi.tiangolo.com/zh/tutorial/testing/)
