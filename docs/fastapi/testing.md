# 接口测试与依赖替换

接口测试需要稳定地模拟身份和文档来源。用依赖替换隔离外部服务，保留 FastAPI 真实的路由、解析和序列化流程。

## 测试替换的是函数对象

测试客户端直接把请求交给应用，无需启动 Uvicorn，也不会占用 8000 端口。

<<< @/../examples/web/test_f19_api.py [web/test_f19_api.py]

字典 `app.dependency_overrides` 的键必须是传给 `Depends` 的同一个函数对象。替换函数可以有自己的参数，本例直接返回测试数据。夹具的 `yield` 把客户端借给测试，`finally` 保证即使断言失败也能恢复现场。

## 一个夹具，三条请求

正常的 `documents()` 每次返回空字典。测试期间，依赖被临时替换成只包含 7 号文档的字典。每一行都在自己的夹具周期内执行。

| 请求 | 处理函数能拿到什么 | 验证结果 |
|---|---|---|
| `GET /documents/7` | 编号 7，数据中有它 | 200，`{"title":"测试手册"}` |
| `GET /documents/8` | 编号 8，数据中没有它 | 404 |
| `GET /documents/bad` | 编号解析失败，处理函数未执行 | 422 |

运行这个文件应看到 `3 passed`。后两项都返回了错误状态，但状态正好符合预期。若只删掉依赖替换那一行，第一项会得到 404，另两项仍会通过。

## 应该在哪一层测什么

| 层次 | 典型用例 | 看什么 |
|---|---|---|
| 纯函数 | 标题清理、字段映射 | 输入输出和异常 |
| 接口层 | 路径编号非法、无权限 | 状态码和 JSON 字段 |
| 数据库集成 | 第二次写入冲突 | 事务有没有完整回滚 |
| 完整流程 | 上传 → 检索 → 下载 → 删除 | 多步之间的数据一致性 |

在 PyCharm 里选择项目根目录运行 pytest，默认会收集 `tests`、`engineering` 和 `web` 中的用例。仅运行本章文件时是 3 条，整套课程用例数会随版本变化。最终工程另有一组只使用临时数据库的接口测试，见下一章。

::: details 自测 · 把替换字典的键写成字符串 "documents"，哪条测试最先暴露问题？
7 号文档的用例。框架按依赖函数对象查找替换项，字符串键不会命中，实际取得空字典，成功请求变成 404。只测两个失败场景就可能漏掉这个错误。
:::

## 测并发、生命周期与数据库隔离

想在一次测试中同时发出两个请求，可以用 HTTPX 的 `ASGITransport`。在 PyCharm 运行 `web/f11_overlap.py`，客户端和应用在同一事件循环中运行。

<<< @/../examples/web/f11_overlap.py#client [web/f11_overlap.py]

[HTTPX 的 ASGI 传输](https://www.python-httpx.org/advanced/transports/#asgi-startup-and-shutdown) 不会自动触发启动和关闭。示例显式进入这个应用自己的生命周期，路由检查 `ready`，退出后再检查资源状态。这里直接使用当前框架的路由生命周期上下文，适合本例的简单应用。独立脚本由 `asyncio.run` 启动。若用异步测试函数，则直接 `await probe()`，避免在已有循环里再建循环。

接着右键 `web/test_fastapi_depth.py` 运行 pytest。十组独立实验中，选下面三个检查自己的测试边界。

| 实验 | 如何隔离 | 仅测 200 会漏掉什么 |
|---|---|---|
| `f04_contract` | 每次创建测试客户端 | 返回额外字段、OpenAPI 模型变动 |
| `f14_pool` | 每次用临时目录建新库 | 失败后第一次写入是否还在 |
| `f18_retry` | 同一用例重开同一文件 | 重启后丢任务、重复写回执 |

::: details 接入完整文档柜时，怎样既用真实数据库又不碰自己的文档？
给 pytest 用例加 `tmp_path` 参数，用下列结构为每个用例创建独立的应用和文件。退出客户端后再操作数据库文件，避免连接仍打开。若要测重启，就在同一用例中用相同路径重新创建应用。

```python
from shelf.app import create_app

def test_empty(tmp_path):
    app = create_app(tmp_path / "empty.db")
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer demo-a"}
        response = client.get("/documents", headers=headers)
        assert response.status_code == 200
        assert response.json() == []
```

测试的身份、数据来源和依赖覆盖不要在多个并行用例间共享。若覆盖项先前已有值，清理时恢复旧值，避免简单清空整张表。
:::

## 自己动手

在 PyCharm 右键 `web/test_f19_api.py` 选择 **Run pytest**，展开三组参数。调试时在 `yield` 和 `finally` 内各打断点，确认每次都清理了替换项。

再写一个不使用夹具的测试，确认正常依赖返回空字典。先单独运行，再运行整个文件。

::: details 展开参考解法与验收结果
```python
def test_real_dependency():
    with TestClient(app) as original:
        assert original.get("/documents/7").status_code == 404
```

追加在原用例之后，即使前面成功读出了 7，这条也应该返回 404。如果只在整组测试中失败，优先排查前一条测试留下的全局状态。
:::

延伸阅读 · [依赖覆盖](https://fastapi.tiangolo.com/advanced/testing-dependencies/) · [接口测试](https://fastapi.tiangolo.com/zh/tutorial/testing/)
