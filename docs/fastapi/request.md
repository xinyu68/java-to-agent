# 从 Spring MVC 到 FastAPI

浏览器发来 `GET /documents/7`，路径里的 7 是一段文本，接口却返回了 JSON 数字。类型转换发生在哪里？先看完整程序，再把普通函数、路由注册和 HTTP 调用拆开。

## 对照已有的 Spring MVC 经验

::: code-group

<<< @/../examples/web/f01_request.py [web/f01_request.py]

```java [Java · Controller 方法]
@GetMapping("/documents/{docId}")
public Map<String, Integer> get(@PathVariable("docId") int docId) {
    return Collections.singletonMap("id", docId);
}
```

:::

`TestClient` 在当前进程里把请求交给应用，无需监听端口。程序发出两次请求，只打印第一次的响应。

```text
200 {'id': 7}
```

两个 `assert` 都通过，所以没有额外输出。第二次请求的路径是 `/documents/oops`，它断言的是校验失败时的状态码。

## 追踪一次 GET

1. 创建 `FastAPI()` 得到 ASGI 应用对象。ASGI 约定了服务器怎样把连接信息和请求事件交给 Python 应用，以及应用如何发回响应。
2. 模块加载时，`@app.get(...)` 把路径、方法和下面的函数关联起来。处理函数此刻还没有收到请求。
3. 请求到达后，路由先匹配路径。FastAPI 根据 `doc_id: int` 将路径中的文本 `"7"` 解析为整数。
4. 业务函数返回字典，响应层把它序列化成 JSON。`result.json()` 又把 HTTP 响应体解析成客户端的 Python 值。

## 先验证失败路径

两次请求中，只有第一次会执行 `return {"id": doc_id}`。`/documents/oops` 已匹配路径，却没能转换为整数，默认响应是 422。路由不存在通常得到 404，已有路径用错方法通常得到 405。排查问题先看状态码，再决定在哪一层下断点。

## 从空文件走到第一个 200

可以在任意装有 FastAPI 和测试客户端依赖的 Python 环境中练习。想复用书中版本，可以[下载工程](/workshop.zip)，在 PyCharm 打开解压后含 `pyproject.toml` 的目录，按[工程环境](../engineering/environment)安装依赖。

用 **New → Python File** 新建 `practice_api.py`。不要命名为 `fastapi.py`，否则导入时可能找到自己。

### 第一步，先调用普通函数

```python
def read_document(doc_id: int):
    print("进入查询", doc_id, type(doc_id).__name__)
    return {"id": doc_id}


print(read_document("7"))
```

输出里的类型是 `str`，结果为 `{'id': '7'}`。普通 Python 函数不会因为你写了 `int` 自动转换字符串。这里刻意传错类型，为下一步准备一组对照。

### 第二步，注册一条路由

把上一段替换为以下完整代码。装饰器紧挨着 `def`，文件末尾用接口描述检查注册结果。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


@app.get("/documents/{doc_id}")
def read_document(doc_id: int):
    print("进入查询", doc_id, type(doc_id).__name__)
    return {"id": doc_id}


print(list(app.openapi()["paths"]))
```

运行后没有“进入查询”，只看到 `['/documents/{doc_id}']`。这说明装饰器已经执行，处理函数还没有被调用。

### 第三步，让客户端发来请求

把下面这段追加到文件末尾，`with` 和 `def` 左端对齐。

```python
with TestClient(app) as client:
    for path in ["/documents/7", "/documents/oops", "/missing"]:
        response = client.get(path)
        print(path, response.status_code, response.json())
```

| 输入 | 预期结果 | 查询函数是否执行 |
|---|---|---|
| `/documents/7` | 200，返回 `{"id":7}` | 执行一次，打印类型 `int` |
| `/documents/oops` | 422，错误位置为 `["path","doc_id"]` | 参数转换失败，跳过 |
| `/missing` | 404 | 没有匹配路径，跳过 |

普通调用与 HTTP 调用都传入字符 7，只有后者经过了框架的请求解析。调试时在函数体内打断点，三个 HTTP 请求只会命中一次。

::: details 自测 · 注册路由之后，直接调用 read_document("7") 会自动得到整数吗？
直接调用仍然返回 `{"id": "7"}`。函数签名里的注解供框架解析请求时使用。即使注册过装饰器，普通函数调用也不会经过 HTTP 参数绑定。
:::

## 追踪一次请求真正走过的代码

请求到了机器，为什么路由断点一次都没进？先分清每层能观察到什么。实际启动时，Uvicorn 接 TCP 连接，解析 HTTP，再按 [ASGI 协议](https://asgi.readthedocs.io/en/latest/specs/www.html) 调用 Python 应用。一次 HTTP 请求会拿到三个参数。

- `scope` 描述本次请求，例如方法、路径、请求头。即使复用 TCP 连接，每次请求也有自己的 HTTP scope。
- `await receive()` 接收消息，请求体可能分成多段。最后还可能收到断开通知。
- `await send(message)` 交给服务器处理响应消息。先有状态与头，再有零到多段内容和结束信号。

FastAPI 建立在 Starlette 上，复用中间件、路由匹配和响应发送等能力。路由匹配后，FastAPI 处理参数绑定、依赖、校验，再调用业务函数并按声明组织响应。异常也可以由处理器转换成响应。

在 PyCharm 右键运行 `web/f01_pipeline.py`。测试客户端直接调用应用，跳过真实端口和 Uvicorn 的协议解析。前四行对应同一个地址模板 `/docs/{key}`。

```text
7    enter matched handler start:200 end
bad  enter matched         start:422 end
8    enter matched handler start:404 end
POST enter                 start:405 end
```

`matched` 在匹配后的路由包装函数里记录，`handler` 才表示进入业务函数。`bad` 已经匹配，但无法转成整数。`8` 是合法整数，查询后才发现文档不存在。POST 没有匹配的方法，框架直接构造 405。下面的中间件在每次发送时旁观消息，不主动读取请求体。

::: details 展开查看怎样记录开始和最后一段
<<< @/../examples/web/f01_pipeline.py#observer [web/f01_pipeline.py]

`more_body` 为真说明还有后续数据。`end` 表示最后一段已经交给下游发送，实现上仍可能有代理缓冲，客户端也可能已经离开。这里共享的 `trace` 仅用于串行演示，并发日志要靠每次独立生成的请求 ID 关联。
:::

::: details 推演一下，如果把地址拼成 /docz/7，日志还会有 matched 吗？
没有。会看到 `enter start:404 end`，这和编号 8 同样返回 404，却少了路由匹配和业务两步。可以在 `verify()` 里先清空 `trace`，调用 `client.get("/docz/7")` 并打印列表确认。
:::

## 自己动手

在 PyCharm 里沿用上面自己写的文件，或打开 `web/f01_request.py`。把新增路由写在第一个 `with TestClient(app)` 之前。

增加 `/status` 接口，返回 `{"ready": True}`。用客户端分别发 GET 和 POST。路由要放在客户端代码之前。

::: details 展开参考解法与验收结果
```python
@app.get("/status")
def status():
    return {"ready": True}
```

在 `with` 内断言 `client.get("/status").json() == {"ready": True}` 和 `client.post("/status").status_code == 405`。如果返回 404，先看调用时装饰器是否已经执行。
:::

延伸阅读 · [FastAPI 第一步](https://fastapi.tiangolo.com/zh/tutorial/first-steps/)
