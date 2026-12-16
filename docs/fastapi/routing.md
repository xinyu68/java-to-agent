# 路由注册与匹配顺序

为什么请求 `/documents/recent`，接口却说文档编号必须是整数？遇到固定路径与动态路径并存，先看它们注册的顺序。

## 装饰器记录了什么

<<< @/../examples/web/f03_routing.py [web/f03_routing.py]

前两个 `assert` 成功时没有输出，最后一行打印 `405`。把这三次请求和一个未注册的地址放在一起，就能分清匹配发生在哪一步。

| 请求 | 匹配情况 | 结果 |
|---|---|---|
| `GET /documents/recent` | 先遇到固定路径 | 200，`{"items":[7,9]}` |
| `GET /documents/7` | 跳过固定路径，参数转成整数 | 200，`{"id":7}` |
| `POST /documents/7` | 路径存在，只允许 GET | 405 |
| `GET /missing` | 无路径匹配 | 404 |

执行模块时，`@app.get("/documents/recent")` 调用装饰器工厂，再把 `recent` 函数交给它。FastAPI 将路径、允许的方法和处理函数等信息保存到路由表。你可以把注册理解成 `recent = app.get("/documents/recent")(recent)`。这和[函数装饰器](../basics/decorators)里计时的用途不同，语法机制相通。

## 把 @app.get 拆成两次调用

下面这段可以独立运行。把装饰器的两次调用分别写出来，就能看到路由表何时发生变化。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


def recent():
    print("执行查询")
    return {"items": [7, 9]}


register = app.get("/documents/recent")
print("注册之前", [r.path for r in app.routes if r.path.startswith("/documents")])
recent = register(recent)
print("注册之后", [r.path for r in app.routes if r.path.startswith("/documents")])

with TestClient(app) as client:
    print(client.get("/documents/recent").json())
```

输出顺序应为以下四行。

```text
注册之前 []
注册之后 ['/documents/recent']
执行查询
{'items': [7, 9]}
```

第一处 `app.get` 接收路径，返回一个等待处理函数的装饰器。第二处 `register(recent)` 接收函数对象，写入路由表。最后 `client.get` 才真的发起请求。你可以临时注释注册那一行，此时查询函数依然存在，客户端却会收到 404。

Spring MVC 中 `@GetMapping` 提供映射元数据，框架在初始化期间发现它。Python 中 `@app.get(...)` 是执行模块时实际发生的函数调用。因此把一个路由写到新文件后，如果没有导入该模块并将对应路由接到应用上，运行中的应用就看不到它。

## 先匹配，再转换

普通的 `{doc_id}` 匹配一个路径段。`doc_id: int` 的转换发生在这条路径命中之后。若把动态路径放在最前面，字符串 `recent` 会先被当作文档编号，转换失败返回 422，系统不会为了它再试下一条路由。

调试时在 `with` 之前临时加入下面两行，检查业务路由在列表中的顺序。

```python
for route in app.routes:
    print(route.path)
```

用 `GET` 读，`POST` 新建，`DELETE` 删除。HTTP 方法是匹配条件的一部分。对只声明 GET 的路径发送 POST，查看响应中 `allow` 头列出了什么。

::: details 自测 · 如果最前面是动态路由，把 doc_id 的类型改成 str，就能访问 recent 函数了吗？
仍然访问不到。动态路由会接受字符串 `"recent"`，直接返回 `{"id":"recent"}`。状态虽然变成 200，命中的函数却依旧不对。测试要同时断言响应内容。
:::

## 自己动手

在 PyCharm 新文件里先运行拆开的版本，再打开 `f03_routing.py`，在两个函数的 `return` 处分别打断点，观察每个 GET 选中了谁。

交换两个路由定义的顺序，先把第一个断言改成打印状态码和响应体，然后观察。

::: details 展开参考解法与验收结果
首条请求变成 422，`detail[0].loc` 包含 `path` 和 `doc_id`。将固定路由移回前面后恢复 200。如果路由允许重新设计，也可以使用 `/documents/by-id/{doc_id}` 消除歧义。
:::

延伸阅读 · [路径参数和顺序](https://fastapi.tiangolo.com/zh/tutorial/path-params/)
