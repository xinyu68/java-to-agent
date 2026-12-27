# 在 PyCharm 启动与调试

上页的 `TestClient` 能拿到 200，浏览器却连不上它。原因很简单，测试客户端在程序内部把请求交给应用，脚本运行完就结束了。浏览器需要一个持续监听地址和端口的程序。

这一页只多一个角色，**Uvicorn**。它像 Spring Boot 应用中的 Web 服务器一样接收连接，再把 HTTP 请求交给应用。两者使用的接口约定不同，Python 这里用的是 ASGI。

## 一次真实请求经过哪里

先看最末一行的三个参数。`app` 指交给服务器的应用，`host="127.0.0.1"` 表示只在本机监听，`port=8000` 是本次选择的端口。外面那层 `if __name__ == "__main__"` 使得其他文件导入 `app` 时不会顺带启动服务。

下面是一个完整的服务器文件。使用[上一章的环境](./request)和 `uvicorn` 0.49.0 即可。这个例子只演示请求绑定，每个合法编号都会得到同一个示例标题。

<<< @/../examples/web/f02_launch.py [web/f02_launch.py]

服务启动后会一直等请求。它不会在控制台主动打印文档。浏览器访问 `http://127.0.0.1:8000/documents/7` 时，Uvicorn 接收连接，应用选中函数并把 `7` 转成整数。浏览器拿到 200 和下面的 JSON。

```json
{"id":7,"title":"接口规范"}
```

| 浏览器请求 | 看到的结果 | 是否进入查询函数 |
|---|---|---|
| `GET /docs` | 可操作的接口文档页 | 否 |
| `GET /openapi.json` | 路径、参数类型等机器可读的描述 | 否 |
| `GET /documents/7` | 200，正文如上 | 是 |
| `GET /documents/oops` | 422，错误位置是 `["path","doc_id"]` | 否 |

`/docs` 页面是根据 OpenAPI 描述生成的。刷新文档页只会请求文档资源。真正的查询发生在浏览器访问业务地址，或者在文档里发送业务请求时。

## 第一次启动服务

在 PyCharm 中，**Run** 和 **Debug** 都会运行这个文件。前者只看控制台，后者还能暂停并查看变量。下面是有电脑时可以直接对照的界面。

| 位置 | 作用 |
| --- | --- |
| Python Packages | 当前项目有 `fastapi` 和 `uvicorn` 就能运行这个服务器。找不到包时可查[当前解释器](../engineering/environment) |
| Project → `web/f02_launch.py` → Run | 独立文件也可以直接运行。启动完成后，控制台会显示监听地址 |
| [本机接口文档](http://127.0.0.1:8000/docs) | 展开 `GET /documents/{doc_id}`，**Try it out** 允许填写参数，**Execute** 发送请求，**Server response** 显示状态、响应头和正文 |
| [本机 OpenAPI 描述](http://127.0.0.1:8000/openapi.json) | `paths` 下的 `/documents/{doc_id}` 对应这个接口，参数说明里能看到 `integer` 和必填标记 |
| Run 面板的 Stop | 停止当前进程并释放监听端口 |

这些链接指向读者自己的电脑，只在相应服务运行时可用。文档页的脚本和样式可能来自外部网络。页面空白时，[业务地址](http://127.0.0.1:8000/documents/7)和 OpenAPI 描述仍可以分别返回数据。

## 调试真实请求

假设 PyCharm 的 Debug 在函数 `return` 行暂停了。此时 Variables 里的 `doc_id` 是整数 `7`，处理函数还没返回。浏览器可能一直在转圈，因为响应还没有生成。Resume 继续运行后，浏览器才会收到上面的正文。

如果这次访问的是 `/documents/oops`，校验阶段就返回了 422，断点没命中也符合预期。与其反复重启服务，不如先看控制台里这次请求的路径、方法和状态码。

## 同一个地址，为什么有时多一个字段

网页的简略列表只需要标题，详情页还要看到来源。可以在问号后带一个开关。`verbose: bool = False` 是有默认值的布尔参数。路由里的花括号没有它，FastAPI 在这里会从查询字符串取值。下面是独立的测试客户端版本，运行后自动结束。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


@app.get("/documents/{doc_id}")
def read_document(doc_id: int, verbose: bool = False):
    doc = {"id": doc_id, "title": "接口规范"}
    if verbose:
        doc["source"] = "guide.md"
    return doc


print(list(app.openapi()["paths"]))
with TestClient(app) as client:
    print(client.get("/documents/7").json())
    print(client.get("/documents/7?verbose=true").json())
```

```text
['/documents/{doc_id}']
{'id': 7, 'title': '接口规范'}
{'id': 7, 'title': '接口规范', 'source': 'guide.md'}
```

`paths` 只有一个条目。两个请求命中的是同一个函数，第一次省略开关使用默认值，第二次文本 `true` 被转换成布尔值 `True`，才执行添加来源的那一行。

## 先确认运行的是哪一个应用

| 现象 | 先区分什么 |
| --- | --- |
| 浏览器连接被拒绝 | 服务有没有成功监听，浏览器端口和控制台是否相同 |
| PyCharm 报地址占用，浏览器却仍有结果 | 可能是旧进程继续响应，新进程没能启动。两个服务使用不同端口时，路由路径可以相同 |
| 文档里没出现刚增加的接口 | 对照启动文件、端口和 `paths`。路由没有纳入应用或设置了 `include_in_schema=False` 都会影响文档 |
| 源码改了，结果一直没变 | 本例没有启用热重载，已启动的进程仍使用原来的代码 |

下一章会出现一个更隐蔽的情况，路径确实登记了，方法也正确，却被另一个函数先接走了。看[路由注册与匹配顺序](./routing)。

延伸查阅 · [FastAPI 调试](https://fastapi.tiangolo.com/zh/tutorial/debugging/) · [Uvicorn 启动设置](https://www.uvicorn.org/settings/)
