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
