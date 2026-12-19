# 在 PyCharm 启动与调试

`TestClient` 在同一个进程内把请求交给应用。现在让 Uvicorn 在本机监听端口，通过浏览器调试一个真实的 HTTP 接口。它会一直运行到你点击 Stop。

## 一次真实请求经过哪里

浏览器连接本机的 8000 端口，Uvicorn 接收请求并交给 `app`。FastAPI 负责匹配路径、转换参数和调用函数，最后由服务器发回响应。

<<< @/../examples/web/f02_launch.py [web/f02_launch.py]

| 浏览器请求 | 看到的结果 | 会执行查询函数吗 |
|---|---|---|
| `GET /docs` | 接口文档页面 | 不会 |
| `GET /openapi.json` | 路径、参数类型等描述 | 不会 |
| `GET /documents/7` | 200，`{"id":7,"title":"接口规范"}` | 会 |
| `GET /documents/oops` | 422，错误指向路径参数 `doc_id` | 不会 |

能看到文档页面，说明服务器可以响应请求。想验证业务结果，还需要发出第三行的请求。

## 第一次启动服务

1. 在 Python Packages 面板检查 `fastapi`、`uvicorn`、`httpx` 三项能否找到。若无法导入，先按[依赖排查](../engineering/dependencies)检查解释器。
2. 在 Project 树右键 `web/f02_launch.py`，选 **Run**。看到 `Application startup complete` 后，打开 [本机接口文档](http://127.0.0.1:8000/docs)。
3. 展开绿色或蓝色的接口条目，选 `GET /documents/{doc_id}`，点击 **Try it out**，在 doc_id 填 7，点 **Execute**。在 Server response 中找状态码、响应头、响应体。
4. 切换到 [OpenAPI 描述](http://127.0.0.1:8000/openapi.json)，在 `paths` 下搜索 `doc_id`。文档里输入框的类型和必填标记来自这份描述。

## 调试真实请求

先停止 Run 面板里的进程，在 `return` 行打断点，右键脚本选 **Debug**。刷新文档页面本身不会调用业务函数，还需点 Execute。暂停后看 `doc_id` 是数字，点击 Resume，等待浏览器显示响应。

应用对象负责路由，Uvicorn 负责监听和传输。这里把 `uvicorn.run` 放在入口保护里，导入 `app` 执行测试时不会顺便启动服务器。调试时只启一个进程，避免断点落在重载出来的子进程上。

## 启动报错先看哪里

- `WinError 10048` 或 `Address already in use` 表示端口已占用。先找前一份 Run 配置点 Stop，或把示例端口改成 8001 并同步改访问地址。
- `Connection refused` 时检查进程是否仍存活、端口是否一致。
- 假如 /docs 的静态资源因网络策略不可用，直接访问 [示例 GET](http://127.0.0.1:8000/documents/7) 或运行配套 TestClient 实验。教程站搜索和代码阅读本身使用本地资源。

::: details 自测 · 把示例端口改成 8001，装饰器里的路径也要改吗？
路径保持 `/documents/{doc_id}`。把浏览器的目标端口改为 8001 即可。端口决定连接哪个监听进程，路径和方法决定这个应用里的哪条路由处理请求。
:::

## 先确认运行的是哪一个应用

在 PyCharm 调试时，浏览器能打开 `/docs`，却找不到刚加的接口。先打开同端口的 `/openapi.json`，在 `paths` 中查找预期路径，再在启动代码调用 `uvicorn.run` **之前**设置断点，使用 Evaluate Expression 查看下面的表达式。

```python
[(route.path, sorted(route.methods or []))
 for route in app.routes if hasattr(route, "methods")]
```

这适合检查本章直接注册的路由。对于拆到 Router 的工程，优先比对 `app.openapi()["paths"]` 中公开的操作，还要留意 `include_in_schema=False` 会隐藏接口。

::: details 进程提示地址已占用，浏览器却还能访问，如何解释？
旧进程仍在监听，刚运行的进程绑定失败。确认 PyCharm 的运行配置、解释器、启动文件和端口，停掉自己的旧服务，在新进程重新运行。若保留两个服务，给第二个明确不同的端口，访问时也要同步修改。调试先用单进程，不开热重载，避免断点落在监控进程。
:::

## 自己动手

按上面的步骤启动 `f02_launch.py`，用浏览器地址栏分别请求 `/documents/7`、`/documents/oops`。观察 Run 面板里的请求日志，确认一次成功、一次校验失败。

给函数增加 `verbose: bool = False`，当它为真时才返回 `source` 字段。修改源码后停止并重新启动，再打开文档。

::: details 展开参考解法与验收结果
```python
def read_document(doc_id: int, verbose: bool = False):
    doc = {"id": doc_id, "title": "接口规范"}
    if verbose:
        doc["source"] = "guide.md"
    return doc
```

保留原有装饰器。分别访问 `/documents/7` 和 `/documents/7?verbose=true`。只有后者多出来源。实验完成后在 PyCharm 停止服务，释放端口。
:::

延伸阅读 · [官方调试说明](https://fastapi.tiangolo.com/zh/tutorial/debugging/)
