# 路由注册与匹配顺序

文档服务有两条 GET 接口，`/documents/7` 查一篇文档，`/documents/recent` 查最近的几篇。第二条明明没有编号，有时却会收到“编号不能转换为整数”。要解释这个现象，先看路由是谁、在什么时候登记的。

## 把 @app.get 拆成两次调用

`@app.get("/documents/recent")` 用到了[函数装饰器](../basics/decorators)。先调用 `app.get` 得到一个等待接收函数的装饰器，再把函数对象交给它。下面把这两个动作分开写。`app.routes` 里还有框架的文档地址，列表推导式只留下以 `/documents` 开头的路径。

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

```text
注册之前 []
注册之后 ['/documents/recent']
执行查询
{'items': [7, 9]}
```

`register(recent)` 传入的是函数本身，此时还没有“执行查询”。直到 `client.get` 发出请求，才有第三行输出。只定义函数、没有执行登记，客户端收到的就是 404。

## 先匹配，再转换

`/documents/{doc_id}` 中普通的花括号可以接纳一个路径段，连 `recent` 这样的文字也能先匹配进来。`doc_id: int` 是匹配之后才检查的条件。这两个步骤如果混在一起想，就会以为框架可以自动找到“最合适”的那条路径。

下面让两个应用使用同一对函数，只改变登记顺序。`build` 每调用一次都创建一个新应用。`app.get(路径)(函数)` 就是上面拆开的两次调用。

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient


def recent():
    return {"items": [7, 9]}


def by_id(doc_id: int):
    return {"id": doc_id}


def build(fixed_first):
    app = FastAPI()
    if fixed_first:
        app.get("/documents/recent")(recent)
        app.get("/documents/{doc_id}")(by_id)
    else:
        app.get("/documents/{doc_id}")(by_id)
        app.get("/documents/recent")(recent)
    return app


for fixed_first in (True, False):
    with TestClient(build(fixed_first)) as client:
        response = client.get("/documents/recent")
        print("固定路径在前", fixed_first, response.status_code)
        if response.status_code == 200:
            print(response.json())
        else:
            print(response.json()["detail"][0]["loc"])
        print("查编号", client.get("/documents/7").json())
```

```text
固定路径在前 True 200
{'items': [7, 9]}
查编号 {'id': 7}
固定路径在前 False 422
['path', 'doc_id']
查编号 {'id': 7}
```

第一次，`recent` 正好符合固定路径，直接进入 `recent()`。第二次，带占位符的路由先被选中，接着 `"recent"` 转换成整数失败，FastAPI 返回 422。它不会回到路由表继续尝试。

如果参数类型换成 `str`，第二次会得到 200 和 `{"id":"recent"}`。状态码正常，调用的却仍然是按编号查询的函数。检查响应内容才能看出差异。把按编号查询设计成 `/documents/by-id/{doc_id}` 也可以从地址结构上消除歧义。

## 装饰器记录了什么

方法也是登记内容之一。配套 `web/f03_routing.py` 使用固定路径在前的顺序，前两个结果用断言检查，程序最后打印 `405`。下面把它们与一个陌生地址放在一起。

| 请求 | 匹配情况 | 结果 |
|---|---|---|
| `GET /documents/recent` | 先遇到固定路径 | 200，`{"items":[7,9]}` |
| `GET /documents/7` | 固定路径不符合，匹配动态路径 | 200，`{"id":7}` |
| `POST /documents/7` | 路径存在，只允许 GET | 405，响应头 `Allow` 中有 GET |
| `GET /missing` | 无路径匹配 | 404 |

Spring MVC 里框架在初始化阶段扫描映射。Python 模块需要真正被导入，装饰器才会执行。把接口放进单独一组 `APIRouter` 后，还需要让应用包含这组路由。[业务分层](./routers)会展示两个文件怎样接起来。

::: details 从装饰器跟到自定义路由

要区分“匹配到路由”和“进入业务函数”，可以记录两次。`web/f01_pipeline.py` 用 `APIRouter(route_class=MarkRoute)` 指定自己的路由类，再通过 `app.include_router(router)` 接入应用。

这个类继承框架的 `APIRoute`。下面是用于记录匹配的部分。`super().get_route_handler()` 取得原本的处理函数。外层返回一个新函数 `marked`，每次请求先记录 `matched`，再用 `await original(request)` 继续参数绑定、依赖处理和调用。

<<< @/../examples/web/f01_pipeline.py#route [web/f01_pipeline.py]

以模板 `/docs/{key}` 和整数参数为例。`GET /docs/bad` 先出现 `matched`，随后返回 422。若声明成 `/docs/{key:int}`，Starlette 在匹配阶段就要求这一段符合整数路径转换器的格式。`bad` 不能匹配，没有其他路由接手时直接返回 404。两种写法对外表现不同。
:::

路由选定后，FastAPI 还得决定一个值从哪里取。下一章把[路径、查询参数和请求体](./params)放在同一次请求里看。

延伸查阅 · [固定路径的顺序](https://fastapi.tiangolo.com/zh/tutorial/path-params/) · [自定义路由](https://fastapi.tiangolo.com/how-to/custom-request-and-route/)
