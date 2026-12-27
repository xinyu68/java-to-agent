# 中间件与请求日志

要把一条慢请求和它的业务日志对应起来，需要在请求刚进入时创建唯一标识。中间件适合处理这种横跨多个接口的工作。

## 读懂 call_next 前后

`@app.middleware("http")` 登记一层围绕 HTTP 请求的处理逻辑。它接收两个参数，`request` 保存本次请求的信息，`call_next` 是把这个请求继续向里交的函数。先给请求放一个编号，再等待路由返回，最后把同一个编号写到响应头里。

`uuid4().hex` 生成随机标识，`perf_counter()` 读出适合计算时间差的计时值。下面用两次读数的差乘以 1000 换算成毫秒。`logger.exception` 会连同异常堆栈一起记录，随后单独的 `raise` 让原始异常继续传递。

<<< @/../examples/web/f10_middleware.py [web/f10_middleware.py]

以一次 `GET /status` 为例，下表把同一个随机编号缩写成 `a17…9f`。实际编号是 32 位十六进制字符串。

| 执行位置 | 当时能看到的值 |
|---|---|
| 进入中间件 | `request.state.request_id = "a17…9f"` |
| 路由读到请求状态 | 返回 `{"id":"a17…9f"}` |
| 中间件拿到响应 | 加入 `X-Request-ID: a17…9f` |
| 服务端业务日志 | `a17…9f /status 200 1.88ms` |
| 客户端打印响应头 | `a17…9f` |

编号和耗时每次会变，断言检查同一次请求的两处编号相等。它和 Java Web 的 Filter 类似，调用下游前准备上下文，返回后补上响应头。

`request.state` 保存当前请求专属的信息。`await call_next(request)` 把请求交给后续处理器，等到取得响应再继续。响应头把标识传给客户端，服务端日志也带同一个编号。这样拿到一条报障记录就能查到那次调用。

## 哪些情况容易误判

- 路由内部抛出由框架处理的 HTTP 异常时通常仍能得到响应。未处理的异常可能直接穿出 `call_next`，应在异常分支记录后继续抛出。
- 对流式响应，拿到响应对象时正文可能还没发完。这里测量的是获得响应头前的时间，不能用它当完整下载时长。
- 请求 URL 的查询串可能含隐私数据。示例只记路径、状态和耗时。对于包含敏感编号的路径，生产环境可以进一步改记路由模板。

认证依赖需要把用户对象传给业务函数，日志中间件需要覆盖大部分请求。两者可以共存，不必把所有处理都挤在一层。

::: details 如果 call_next 抛出未被处理的异常，客户端一定有这个响应头吗？
没有这个保证。示例在异常分支记录编号后重新抛出，执行不到设置响应头那一行。由框架转换成普通响应的 404 则会回到中间件的正常路径。
:::

## 预检为什么绕过业务，还能拿到追踪编号

跨域资源共享（CORS）是一套浏览器和服务器协商哪些网页可以读取响应的机制。`web/f01_pipeline.py` 的 `build` 函数先登记 CORS，再登记第一章的 `Observe` 观察器。下面是这两次登记的节选。后加的 Observe 在外层，请求先到它，返回时最后经它处理。

<<< @/../examples/web/f01_pipeline.py#cors [web/f01_pipeline.py]

浏览器在跨域 GET 需要携带自定义头时，可能先发一条 OPTIONS 预检，询问目标服务是否允许这样访问。脚本让 `Origin` 表示网页来源，`Access-Control-Request-Method: GET` 表示打算使用的方法。下面两行分别来自 `https://reader.example` 和 `https://outside.example`。

```text
OPTIONS enter start:200 end
OPTIONS enter start:400 end
```

第一行允许来源，第二行换成站外来源。两次都由 CORS 直接答复，业务路由没有运行。交换两层顺序后，预检在到达 Observe 前就结束。`allow_headers` 管请求允许携带的头，`expose_headers` 决定前端脚本可以读取哪些额外响应头。

::: details 为什么站外来源直接 GET，测试客户端仍能收到 200？
CORS 控制浏览器脚本能否读取跨域结果。脚本最后还发了一个带站外 Origin 的 GET，服务端可以正常执行，浏览器看到缺少允许来源的响应头才限制网页读取。敏感接口仍要认证与授权。

并发追踪时将编号放在本次 `request.state`，传给下游调用和日志。避免用全局变量记录“当前请求”。返回头的时间可在 `call_next` 返回时估算，完整流耗时则应像 [ASGI 实验](./request) 一样记录最后的 body 消息，并分别记录异常与取消。
:::

## 连续三条请求要留下几个编号

这次用递增的短编号代替随机值，只为看清顺序。`iter` 把列表变成迭代器，`next` 每次取下一个编号。请求先经过中间件，故意让第三条请求找不到路由。

```python
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

app = FastAPI()
ids = iter(["r1", "r2", "r3"])


@app.middleware("http")
async def trace(request: Request, call_next):
    request.state.key = next(ids)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.key
    return response


@app.get("/status")
def status(request: Request):
    return {"id": request.state.key}


with TestClient(app) as client:
    for path in ["/status", "/status", "/absent"]:
        r = client.get(path)
        print(r.status_code, r.headers["X-Request-ID"], r.json().get("id"))
```

```text
200 r1 r1
200 r2 r2
404 r3 None
```

前两次每行的两个编号都相同，行与行之间又不同。第三次没进入 `status`，默认错误体里没有 `id`，中间件仍在响应头上写了 `r3`。固定三个编号仅供这一组顺序请求演示。

下一章关注 `await` 期间服务器能否继续处理[另一条请求](./async)。

延伸阅读 · [中间件](https://fastapi.tiangolo.com/zh/tutorial/middleware/)
