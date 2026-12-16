# 从 Spring MVC 到 FastAPI

你的文档查询函数已经可以通过 `search("接口")` 调用。现在让另一段程序通过 HTTP 发来请求。第一步先缩小到“根据编号查一份文档”，看清请求到底经过哪些环节。

## 从空文件走到第一个 200

第一次来可以先[下载工程](/workshop.zip)，在 PyCharm 打开解压后含 `pyproject.toml` 的目录，按[工程环境](../engineering/environment)安装依赖。已有工程时，直接右键运行 `engineering/e02_environment.py` 检查依赖。

看到 `fastapi` 的版本后，在 `web` 目录用 **New → Python File** 新建 `practice_api.py`。不要命名为 `fastapi.py`，否则导入时可能找到自己。这里用 `TestClient` 在进程内发送请求，无需单独启动服务。

### 第一步，先调用普通函数

```python
def read_document(doc_id: int):
    print("进入查询", doc_id, type(doc_id).__name__)
    return {"id": doc_id}


print(read_document("7"))
```

输出里的类型是 `str`，结果为 `{'id': '7'}`。普通 Python 函数不会因为你写了 `int` 自动转换字符串。这里刻意传错类型，为下一步准备一组对照。

### 第二步，注册一条路由

删除上一步最后一行直接调用。在函数定义上方加上以下内容，让最后一行紧挨着原来的 `def`。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


@app.get("/documents/{doc_id}")
```

再次 Run，正常情况下会直接结束，没有“进入查询”。此时已经执行了装饰器，处理函数还没有被调用。可以在函数定义**下方、缩进退到最左端**追加 `print(list(app.openapi()["paths"]))`。再运行就能看到 `['/documents/{doc_id}']`。如果列表为空，检查打印语句是否放在定义之前。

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

普通调用与 HTTP 调用都传入字符 7，只有后者经过了框架的请求解析。现在能解释 **为什么断点只停一次**，就可以对照工程里的简洁写法。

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

右键 **web → f01_request.py → Run**，看到 `200 {'id': 7}` 后，检查下方是否显示正常退出。两个 `assert` 通过时都没有额外输出。后面的接口实验也会用断言自动核对结果。

## 追踪一次 GET

1. 创建 `FastAPI()` 得到 ASGI 应用对象。ASGI 约定了服务器怎样把连接信息和请求事件交给 Python 应用，以及应用如何发回响应。
2. 模块加载时，`@app.get(...)` 把路径、方法和下面的函数关联起来。处理函数此刻还没有收到请求。
3. 请求到达后，路由先匹配路径。FastAPI 根据 `doc_id: int` 将路径中的文本 `"7"` 解析为整数。
4. 业务函数返回字典，响应层把它序列化成 JSON。`response.json()` 又把 HTTP 响应体解析成客户端的 Python 值。

## 先验证失败路径

在 `return {"id": doc_id}` 上打断点，两次请求只会命中一次。`/documents/oops` 已匹配路径，却没能转换为整数，默认响应是 422。路由不存在通常得到 404，已有路径用错方法通常得到 405。排查问题先看状态码，再决定在哪一层下断点。

## 自己动手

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
