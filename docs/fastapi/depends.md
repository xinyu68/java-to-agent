# Depends 依赖注入

列表接口和详情接口都要知道当前读者。如果把读请求头、验证身份、读取用户信息分别复制两遍，规则很容易分叉。先用一个教学请求头来观察依赖解析，然后再把它替换成真正的身份检查。

## 从 Spring 的注入思路出发

Spring 常把生命周期长的 Service 注入 Controller。FastAPI 的 `Depends` 描述“处理当前请求前，先调用谁，拿哪个返回值”。框架还能从依赖函数的签名里继续发现请求参数，组装成依赖图。

先拿掉权限判断，只保留一个返回名字的函数。`Depends` 的参数是函数对象。路由参数 `name` 的值由框架调用它得到。`Annotated[str, ...]` 的前半段告诉读者结果是字符串，后半段告诉框架去哪儿取。

```python
from typing import Annotated

from fastapi import Depends, FastAPI, Header
from fastapi.testclient import TestClient

app = FastAPI()


def reader(x_reader: Annotated[str, Header()]):
    return x_reader.strip()


@app.get("/me")
def me(name: Annotated[str, Depends(reader)]):
    return {"reader": name}


with TestClient(app) as client:
    print(client.get("/me", headers={"X-Reader": "alice"}).json())
    print(client.get("/me").status_code)
```

```text
{'reader': 'alice'}
422
```

两次调用的是同一个客户端。第一次，框架按 `reader` 的签名查找 `X-Reader`，把返回值交给 `me`。第二次没有这个头，连 `reader` 都没进去就失败了。

## 从一条正常请求开始

```http
GET /documents HTTP/1.1
X-Reader: alice
```

把这条请求单独拿出来，先让 `reader` 取出 `"alice"`。`allowed` 收到它并正常结束。接着 `documents` 再次需要同一个依赖，框架从本次请求的缓存取回 `"alice"`，响应为 `{"reader":"alice"}`。这条路径有两个地方依赖 `reader`，真正读头部的函数只执行一次。

## 一次请求如何执行

下面的 `allowed` 是一个只负责检查的依赖，放在装饰器的 `dependencies` 列表中。它需要读者名，路由也需要。一次 GET 会不会把读者读两遍？

1. `reader` 声明 `Header()`，默认把 Python 变量 `x_reader` 映射到 HTTP 头 `X-Reader`。未提供时框架报 422。
2. `allowed` 需要 `reader` 的返回值。传入 `guest` 时它抛 403，业务函数不会执行。
3. `documents` 本身也需要 `reader`。同一次请求里相同依赖通常会复用已经得到的结果。观察 `calls`，每个真正进入 `reader` 的请求只记一次。
4. 依赖返回值被填到 `name`，路由只处理业务逻辑。`Annotated` 把类型提示与注入说明放在一起。

<<< @/../examples/web/f08_depends.py [web/f08_depends.py]

## 对照四次请求的执行路径

按脚本顺序从空的 `calls` 开始。这个列表只是为了记录实验结果，和框架内部的依赖缓存是两件事。

| 头部 | reader | allowed | documents | 对外结果 |
|---|---|---|---|---|
| 无 | 未进入 | 未进入 | 未进入 | 422 |
| `guest` | 记录一次 | 抛出异常 | 未进入 | 403 |
| `alice` | 记录一次 | 正常结束 | 返回字典 | 200 |
| 仍为 `alice` | 再记录一次 | 正常结束 | 返回相同内容 | 200 |

```text
{'reader': 'alice'} ['guest', 'alice']
{'reader': 'alice'} ['guest', 'alice', 'alice']
```

比较最后两次的增量。每个新请求都要重新读头，且每次只追加一个名字。这个依赖缓存不负责跨请求保存用户信息，也不会把同一个客户端当作同一个请求。

两种注入位置各有用途。`dependencies=[Depends(allowed)]` 让检查发生，路由不需要它的返回值。`name: Annotated[str, Depends(reader)]` 告诉框架把已解析的值送到参数里。若把 `allowed` 的异常改成 `return False`，这条依赖只会正常返回一个被忽略的布尔值，原先的 403 断言就会失败。要终止请求，应明确抛出 HTTP 异常。

## 为什么传函数名而不加括号

`Depends(reader)` 把可调用对象交给框架，下一次请求时再调用。`Depends(reader())` 会在定义阶段就尝试执行它，缺少请求参数或得到不可调用的值。只有“工厂函数返回另一个依赖函数”才适合在里面写一次调用。

这个请求头由调用者填写，不能构成认证凭据。稍后会用[身份与资源权限](./auth)里的令牌映射来替换。[事务与会话](./transactions)会用 `yield` 依赖实现会话清理。

::: details 对同一个 TestClient 再发一次不带头的请求，会沿用 alice 吗？
不会。这里在每次 `get` 时单独设置头，下一次请求没有这个头就得到 422。若在 `TestClient` 构造时设置默认头，后续请求会再次携带它。此时是客户端行为，和依赖缓存无关。
:::

## 用一份临时字典看清 yield 在哪里暂停

假设每个请求要借一份只能用一次的资料。读完 7 号应该清理，读不到 8 号也应该清理。你可能在 Java 中用 `try ... finally` 包围业务代码。这里把借出和归还写进同一个依赖，让每个使用它的路由都遵守相同约定。

下面的 `marks` 是局部列表，记录四个时刻。`borrow` 为每次请求创建一份新字典，执行到 `yield rows` 就暂停，字典交给查询函数使用。`finally` 负责清理，正常返回和抛出异常都会走到。

<<< @/../examples/web/f08_lease.py [web/f08_lease.py]

```text
200 borrow read release returned
404 borrow read release returned
```

1. `Depends(borrow)` 让 FastAPI 管理这个生成器。执行到 `yield rows` 时，函数暂停，路由拿到的就是那份字典。
2. 路由要么复制出标题，要么抛出 `HTTPException`。结束依赖时，正常路径从 `yield` 后继续，异常路径会把异常传回生成器。`finally` 对两条路径都生效。
3. `returned` 记录进程内 `TestClient.get` 返回。它能证明这一次调用结束后资源已清理。要判断响应发送过程中是否还占着资源，需要在发送过程中另设观测点。

::: details 反例 · 去掉 finally，只在 yield 后面清理会怎样？
假设把 `rows.clear()` 和记录 `release` 的语句直接写在 `yield rows` 后面。正常结束会继续执行后面的语句。发生异常时，异常会在暂停位置重新抛出，普通的后续语句便会跳过。

| 写法 | 查到 7 号 | 没查到 8 号 |
| --- | --- | --- |
| 在 `finally` 清理 | borrow → read → release → returned | borrow → read → release → returned |
| 只在 `yield` 后面顺写 | borrow → read → release → returned | borrow → read → returned |

锁、文件和数据库连接都不能依赖一条只有正常路径才走得到的语句来释放。
:::

## 一次请求里相同依赖也能执行两次

下面的程序对同一份输入创建两个小应用。`use_cache` 默认是 `True`。第二次关闭的只是路由参数这一处的缓存复用，前面的检查仍然需要先取值。

```python
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient


def observe(reuse):
    app = FastAPI()
    calls = []

    def reader():
        calls.append("alice")
        return "alice"

    def allowed(name=Depends(reader)):
        assert name == "alice"

    @app.get("/documents", dependencies=[Depends(allowed)])
    def documents(name=Depends(reader, use_cache=reuse)):
        return {"reader": name}

    with TestClient(app) as client:
        print(client.get("/documents").json(), calls)


observe(True)
observe(False)
```

```text
{'reader': 'alice'} ['alice']
{'reader': 'alice'} ['alice', 'alice']
```

两个响应完全一样，第二次多做了一次读取。这里 `assert` 只是确认示例总会拿到同一值。真实的权限判断要像开头的应用一样显式抛出异常。

路由的基本用法到这里就够了。下面用到[连接池与事务](./transactions)和[流式响应](./sse)，也可以先读[下一章的路由拆分](./routers)。

## 进阶回访 · 同一条 SSE，连接为什么晚还了十分钟

SSE 是服务端向客户端连续发送事件的一种方式。假设查询只用 10 毫秒，之后响应却要持续十分钟。`web/f08_scope.py` 让 SQLAlchemy 池里只有一条连接。`checkedout()` 返回当前借出的连接数，这里 1 表示池已占满，0 表示已经归还。脚本立即发完两段，只比较先后顺序，十分钟是示意。

```text
function open:1 copy:1 route:1 close:0 first:0 last:0 return:0
request  open:1 copy:1 route:1 first:1 last:1 close:0 return:0
```

先沿依赖图走。`stream` 需要 `copy_value` 和 `borrow`，而 `copy_value` 也需要 `borrow`。两条路径的依赖和作用域相同，所以只借一次连接。`copy_value` 把查询结果复制成普通整数，`stream` 返回一个稍后才迭代的响应对象。

<<< @/../examples/web/f08_scope.py#scopes [web/f08_scope.py]

- `yield db` 前是进入资源上下文，暂停时把连接交给依赖方。退出时由 `with` 归还连接，遇到异常也会退栈。`close` 是正常退出后加的观测点。
- `scope="function"` 在业务函数返回后、发送响应前退出，第一段开始时已经没有占用。
- `scope="request"` 是这个版本中 `yield` 依赖的默认选择，响应发送完成后再退出。若客户端读取慢，连接可能长期无法归还。

::: details 让生成器继续用 db 查询，能保持 function 作用域吗？
此时连接已经关闭。优先在路由内把必要字段查完，或让生成器在每次分页时独立短借、读完即还。确实依赖一个长游标时要控制并发、超时和取消清理，并给其他请求预留连接。

嵌套的 `yield` 依赖也有顺序要求。外层服务依赖内层连接，应先退出服务，再归还连接。请求级的生成器依赖不能围绕更早退出的函数级生成器依赖。把 `use_cache=False` 设在某个依赖点会要求重新执行该次依赖，若重复借连接，在这个容量为一的池中可能直接等到超时。
:::

本实验对应 FastAPI 0.139.2 的 [yield 与作用域](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/)。需要跨请求共享的引擎放在 [应用生命周期](./deploy)，事务成功与否要在决定 HTTP 状态前明确下来。

延伸查阅 · [声明依赖与子依赖](https://fastapi.tiangolo.com/tutorial/dependencies/sub-dependencies/) · [资源释放时机](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/)
