# 从 Spring MVC 到 FastAPI

在浏览器里输入文档地址，屏幕上出现 `{"id":7}`。写 Python 的人只定义了一个收整数、返回字典的函数。谁来读地址里的 `7`，又是谁把字典变成 HTTP 响应？

先把一次调用拆开。**先有一条规则，后有一次请求。** 规则说“用 GET 访问这个地址，就去找这个函数”。请求到达以后，FastAPI 才去取参数、调用函数、组织响应。

## 普通函数先收到了什么

`doc_id: int` 是[类型注解](../basics/typing)。如果直接把字符串 `"7"` 传给普通 Python 函数，注解本身不会替我们做转换。

```python
def read_document(doc_id: int):
    print("函数收到", type(doc_id).__name__)
    return {"id": doc_id}


print(read_document("7"))
```

```text
函数收到 str
{'id': '7'}
```

单引号里的 `'7'` 说明它仍是字符串。现在让一个请求带着 `7` 进入函数。

## 从空文件走到第一个 200

下面是一个完整的 Python 文件，在 PyCharm 里作为普通脚本运行即可，不需要另开服务器。第一次接触 FastAPI 时，先认识四个名字。

| 写法 | 在这一行发生的事 |
| --- | --- |
| `FastAPI` | 从 `fastapi` 包里导入的类，用来创建一个 Web 应用 |
| `app = FastAPI()` | 创建对象并把它命名为 `app`。这个应用会保存自己能处理哪些请求 |
| `@app.get("/documents/{doc_id}")` | [装饰器](../basics/decorators)。给紧接着的函数登记一条 GET 路由。花括号表示路径中这一段可以变化，取到的值起名 `doc_id` |
| `TestClient(app)` | 应用的测试客户端，在当前进程里模拟 HTTP 调用，响应也直接回到这里 |

`client.get` 发起读取，`client.post` 使用另一种 HTTP 方法。每个响应都有 `status_code` 表示状态，`json()` 把响应正文解成 Python 对象。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


@app.get("/documents/{doc_id}")
def read_document(doc_id: int):
    print("函数收到", type(doc_id).__name__)
    return {"id": doc_id}


print("登记完成")
with TestClient(app) as client:
    response = client.get("/documents/7")
    print(response.status_code, response.json())
    print(client.post("/documents/7").status_code)
```

```text
登记完成
函数收到 int
200 {'id': 7}
405
```

“登记完成”先出现。Python 读到函数定义时，装饰器已经把函数登记进路由表，函数体暂时没有执行。`with` 在函数外面，从这里开始才有请求进来。它也负责最后关掉客户端。

第一次请求有四步。

1. `GET /documents/7` 的方法和路径都符合规则，路径参数 `doc_id` 取到文本 `"7"`。
2. FastAPI 根据同名参数上的 `int` 尝试转换，得到整数 `7`。所以这次函数里看到的是 `int`。
3. 函数返回 Python 字典。FastAPI 将它序列化，响应状态默认 200，正文是 JSON 文本 `{"id":7}`。
4. 客户端调用 `response.json()` 把正文再读成字典。打印字典时键外面出现单引号，数字外面没有引号。

第二次请求的地址完全一样，换成了 POST。这里只登记了 GET，于是收到 405，函数没有再打印一遍。名字相似的 `app.get` 和 `client.get` 正好在请求两端，前者定义规则，后者使用规则。

::: details 运行环境与配套文件

本篇验证环境为 Python 3.12、FastAPI 0.139.2、Starlette 1.10.0。使用[PyCharm 的 Python Packages](../engineering/environment)时，独立项目可以选择 `fastapi` 0.139.2 和测试客户端依赖 `httpx2` 2.18.1。书中这版 Starlette 优先导入 `httpx2`，也保留 `httpx` 的兼容路径。前一篇普通网络客户端仍用 `httpx` 0.28.1。完整工程已在清单里列出这些依赖。

脚本可以叫 `first_api.py`。名字取成 `fastapi.py` 时，导入有可能先找到自己的文件。配套的 `web/f01_request.py` 将成功和错误结果写成断言，正常运行只打印成功的一行。
:::

## 先验证失败路径

如果没有进入函数，是没找到路由，还是参数有问题？下面只记录真正进入函数的编号。`calls` 是一个空列表，`append` 在末尾加一项。`detail` 是默认校验错误中的错误列表，`loc` 指出出错的位置。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()
calls = []


@app.get("/documents/{doc_id}")
def read_document(doc_id: int):
    calls.append(doc_id)
    return {"id": doc_id}


@app.get("/status")
def status():
    return {"ready": True}


with TestClient(app) as client:
    for path in ["/documents/7", "/documents/oops", "/missing", "/status"]:
        response = client.get(path)
        print(path, response.status_code)
        if response.status_code == 422:
            print(response.json()["detail"][0]["loc"])
    print("查询过", calls)
    print("POST /status", client.post("/status").status_code)
```

```text
/documents/7 200
/documents/oops 422
['path', 'doc_id']
/missing 404
/status 200
查询过 [7]
POST /status 405
```

`oops` 占据了编号的位置，所以路由已经匹配。它转不成整数，FastAPI 在调用函数前返回 422。`path` 指路径，`doc_id` 指参数名。`/missing` 连路径都没匹配上，得到 404。`/status` 由另一个函数处理，当然也不会在查询列表里留下编号。

## 对照已有的 Spring MVC 经验

在 Spring MVC 里，`@GetMapping("/documents/{docId}")` 登记 GET 方法和路径，`@PathVariable("docId") int docId` 描述绑定目标。这里路径模板中的 `doc_id` 与函数参数同名，FastAPI 据此识别来源。

Python 的装饰器在模块执行时调用。登记过以后，代码如果直接调用 `read_document("7")`，仍然是最开始的普通函数调用。框架的参数转换发生在请求处理过程中。把业务函数和 HTTP 接口分开测试时，这个区别很重要。

## 追踪一次请求真正走过的代码

真实服务里，Uvicorn 接收连接，FastAPI 在 Starlette 提供的路由等能力之上处理校验与调用。下面是配套 `web/f01_pipeline.py` 的另一组数据。这个服务只存有文档 7，路由换成 `/docs/{key}`。日志按执行顺序整理，`matched` 代表进入匹配后的包装函数，`handler` 才代表调用查询函数。

| 请求 | 经过的步骤 | 最后发生了什么 |
| --- | --- | --- |
| GET /docs/7 | enter → matched → handler → start:200 → end | 读到文档 |
| GET /docs/bad | enter → matched → start:422 → end | 绑定编号失败 |
| GET /docs/8 | enter → matched → handler → start:404 → end | 编号合法，查不到记录 |
| GET /docz/7 | enter → start:404 → end | 地址拼错，没匹配路由 |
| POST /docs/7 | enter → start:405 → end | 路径存在，方法不允许 |

两种 404 的状态码相同。看 `handler` 有没有出现，就能区分该去查路由还是查数据。

::: details 进阶查阅 · ASGI 的 scope、receive 和 send

ASGI 是 Python 异步服务器和应用之间的接口约定。`scope` 带着本次请求的方法、路径和请求头。`await receive()` 等待请求消息，正文可能分多次送达。`await send(message)` 交出响应消息，先有状态和响应头，再有正文。

下面是 `web/f01_pipeline.py` 的观察器节选，挂在应用外面。`__call__` 让实例能像函数一样被调用。`capture` 代替原来的 `send`，先记下事件再把消息传出去。`uuid4().hex` 为每次请求生成标识，`setdefault` 在字典缺键时放入初始值。完整脚本还包含路由、出错处理和测试客户端。

<<< @/../examples/web/f01_pipeline.py#observer [web/f01_pipeline.py]

`more_body` 为真时还有后续正文。`end` 只能说明最后一段已经交给下一层发送，代理可能还在缓冲。共用列表适合本例的顺序请求，真实并发请求要按标识分开追踪。[中间件与请求日志](./middleware)会继续讲这一层。
:::

下一章把测试客户端换成浏览器，看看 [PyCharm 怎样启动真正监听端口的服务](./launch)。

延伸查阅 · [FastAPI 第一步](https://fastapi.tiangolo.com/zh/tutorial/first-steps/) · [测试客户端](https://fastapi.tiangolo.com/tutorial/testing/) · [ASGI 的 HTTP 消息](https://asgi.readthedocs.io/en/latest/specs/www.html)
