# 同步、异步与阻塞

一个摘要接口需要标题和标签。旧 SDK 用同步调用取标题，标签服务提供异步接口。两次查询互相独立，如果在事件循环里直接调用旧 SDK，其他任务也得跟着等。

## 谁负责把工作交给线程池

| 写法 | FastAPI 默认处理方式 | 适用场景 |
|---|---|---|
| `def` 路由或普通同步依赖 | 在线程池里执行 | 同步数据库驱动、同步 SDK |
| `async def` 路由 | 在事件循环中执行 | 等待异步网络和异步数据库 |
| 在异步路由中直接调用自己的同步函数 | 当前线程直接执行 | 只有短小、确定不阻塞的运算 |

## 在同一个请求里并发查询

`time.sleep` 会让当前线程停下来，`await asyncio.sleep` 则会把执行机会交还给[事件循环](../engineering/asyncio)。`asyncio.to_thread(legacy_title)` 把普通函数交给线程执行，`asyncio.gather` 一起等待两项工作，并按传入的顺序交回结果。

<<< @/../examples/web/f11_async.py [web/f11_async.py]

```text
{'title': '接口规范', 'tags': ['HTTP']}
```

假设忽略调度开销，从 `GET /summary` 进入路由开始计时。工作线程为标题等待约 20 毫秒，事件循环同时启动标签查询。标签协程等待时会交还控制权，循环还可以接别的任务。两项都成功后，`gather` 按参数顺序把结果交给 `title, tags`，两次等待理想情况下只占约 20 毫秒。

`asyncio.gather` 把两个相互独立的等待重叠起来。旧函数使用同步等待，所以交给 `asyncio.to_thread`。如果两次调用有依赖，例如先查权限再读取受保护的正文，就应该先等授权成功再查正文。

## 在哪个线程上等待

`legacy_title` 在工作线程上暂停，`get_tags` 在事件循环上等待。把它们按顺序分别 `await`，理想等待时间就会从大约 20 毫秒变成 20 加 20 毫秒。两次返回的业务内容却一样。

| 写法 | 调用顺序 | 结果 |
| --- | --- | --- |
| `asyncio.to_thread(legacy_title)` | 将函数交给工作线程 | 等待后得到标题 |
| `asyncio.to_thread(legacy_title())` | Python 先在当前线程执行括号内的调用 | 先阻塞，接着线程试图调用返回的字符串，抛出 `TypeError` |
| `asyncio.gather(legacy_title(), get_tags())` | 同步函数仍在实参求值时执行 | 返回的字符串无法作为协程等待 |
| 在异步路由里用 `asyncio.run` | 试图在同一线程启动第二个事件循环 | 已有服务器管理的循环，直接使用 `await` 即可 |

给外部服务加超时还要考虑取消。取消等待方不一定能中止线程中已经执行的同步请求，旧客户端本身也要有超时。

## 把同样的等待放进三种接口

`web/f11_overlap.py` 使用测试客户端，每轮并发请求同一个地址两次。每次开始记 `+`，等待 40 毫秒，结束记 `-`。一组实测输出如下。

```text
/block      +-+- 83 ms
/cooperate  ++-- 48 ms
/worker     ++-- 43 ms
```

<<< @/../examples/web/f11_overlap.py#setup [web/f11_overlap.py]

第一行在事件循环内直接阻塞，第二次连开始标记都写不进去。第二行主动让出执行权，另一个请求趁机开始。第三行用普通 `def` 路由，框架将同步工作交给线程池，线程充足时也能重叠。机器调度会改变耗时和工作线程顺序，比较标记比断言毫秒数可靠。这个实验没有经过真实网络。

::: details 把同步数据库函数放进 async def 后，FastAPI 会替你切线程吗？
直接调用的普通辅助函数仍在调用线程上。已有同步 ORM 可以保留同步路由，或把包含创建、使用和关闭 Session 的完整工作交给受限线程池。换成异步驱动后，使用 `await session.execute(...)`，并发任务各用自己的 AsyncSession，详见 [SQLAlchemy 并发说明](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#using-asyncsession-with-concurrent-tasks)。

线程池和数据库连接池分别排队。增加线程却没有增加可用连接，可能只把等待从前者搬到后者。压测时分别记录等待借连接的时间、SQL 执行耗时和请求尾延迟。
:::

## 请求是在哪里停下的

一个预览接口约定 `limit` 只能是 1 到 3。输入 0 时，理想情况是预览函数一次都没被调用。输入 2 时，参数合法，仍可能等不到下游结果。两种错误都没有正文预览，但要修的代码不同。

```python [页面示例 · 可单独运行]
import asyncio
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.testclient import TestClient

app = FastAPI()
steps = []

@app.get("/preview")
async def preview(limit: Annotated[int, Query(ge=1, le=3)]):
    steps.append("entered")
    try:
        async with asyncio.timeout(0):
            await asyncio.sleep(0)
    except TimeoutError:
        raise HTTPException(504, "预览超时") from None
    return {"count": limit}

with TestClient(app) as client:
    for n in [0, 2]:
        steps.clear()
        response = client.get("/preview", params={"limit": n})
        print(n, response.status_code, steps)
```

```text
0 422 []
2 504 ['entered']
```

`TestClient` 在本进程里向应用发请求，`params` 把字典放到问号后面。`Query(ge=1, le=3)` 表示至少 1、最多 3。`HTTPException` 的第一个参数是接口要返回的状态码，`from None` 让这次抛出只展示主动转换后的异常。

先读 422 那行。连 `steps.append` 都没执行，排查重点是请求参数和类型声明。504 那行已经进入端点，例子用零等待预算和一次让出执行权来稳定触发超时。正常业务要根据实际耗时留出预算。后面[流式输出](./sse)再看第三种情况，用户已经收到内容才断线。

## 标签超时和没有标签怎么分开

标题是必需的，标签只影响展示。这里用 `asyncio.Event` 表示一个迟迟没到的结果。没有人设置这个事件，等待会一直持续到 10 毫秒的期限。`asyncio.timeout` 在退出超时范围时抛出 `TimeoutError`，所以捕获写在范围外面。

```python
import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

app = FastAPI()


async def optional_tags(ready):
    try:
        async with asyncio.timeout(0.01):
            if not ready:
                await asyncio.Event().wait()
            return []
    except TimeoutError:
        return None


@app.get("/summary")
async def summary(ready: bool):
    tags = await optional_tags(ready)
    return {"title": "接口规范", "tags": tags}


with TestClient(app) as client:
    for ready in (True, False):
        print(client.get("/summary", params={"ready": ready}).json())
```

```text
{'title': '接口规范', 'tags': []}
{'title': '接口规范', 'tags': None}
```

`[]` 表示查询已经完成，确实没有标签。`None` 序列化为 JSON 的 `null`，表示这一次没拿到结果。页面可以暂时隐藏标签，却不能据此删除以前保存过的标签。授权这种必须成功的步骤也不能这样降级。

下一章在[文件上传](./upload)里会遇到另一个需要等待的操作，`await file.read(...)`。

延伸阅读 · [FastAPI 并发与异步](https://fastapi.tiangolo.com/zh/async/)
