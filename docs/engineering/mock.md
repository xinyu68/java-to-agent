# Mock 与外部依赖

一份文档需要补上标题。服务按编号查一次，找到就带回标题，查不到就标记缺失，读超时就留给下一轮。现在只想确认这三条判断有没有写对。总不能每次等到网络足够慢，才能看到第三条分支。

## Mock 怎样记住每一次调用

如果 `lookup(7)` 表示查文档 7 的标题，测试时可以让它直接回答“指南”。只要调用方式相同，就可以用一个事先约定好答案的对象代替真正的查询函数。Python 标准库 `unittest.mock` 里的 `Mock` 就能充当这个替身。

创建时的 `return_value` 是每次调用要返回的值。对象还会保存调用次数 `call_count` 和参数列表 `call_args_list`。列表里的 `call(7)` 表示一次传入了 7 的调用记录。

```python
from unittest.mock import Mock

lookup = Mock(return_value="指南")
print(lookup.call_count)
print(lookup(7))
print(lookup(8))
print(lookup.call_args_list)
```

```text
0
指南
指南
[call(7), call(8)]
```

这里有个容易忽略的地方。即使传错编号，替身也会照样回答“指南”。所以只比较标题，发现不了把 7 写成 8 的错误。

## 先测业务判断，再看调用记录

`enrich` 的第二个参数是查询函数。`enrich(7, lookup)` 把函数交进去，执行到 `lookup(doc_id)` 才真正查询。两处括号对应不同的调用。

如果希望查询时抛出异常，创建替身时可以指定 `side_effect=TimeoutError()`。检查交互的 `lookup.assert_called_once_with(7)` 还要求它总共只被调用了一次，并且这一次传入了 7。

下面一整块是 `test_lookup.py`，按[上一章](./pytest)的方式在 PyCharm 里选择 **Run pytest**。三条用例分别创建自己的替身，调用记录互不影响。

```python
from unittest.mock import Mock


def enrich(doc_id, lookup):
    try:
        title = lookup(doc_id)
    except TimeoutError:
        return {"state": "retry"}
    if title is None:
        return {"state": "missing"}
    return {"state": "ok", "title": title}


def test_found():
    lookup = Mock(return_value="指南")
    assert enrich(7, lookup) == {"state": "ok", "title": "指南"}
    lookup.assert_called_once_with(7)


def test_missing():
    lookup = Mock(return_value=None)
    assert enrich(7, lookup) == {"state": "missing"}
    lookup.assert_called_once_with(7)


def test_slow():
    lookup = Mock(side_effect=TimeoutError())
    assert enrich(7, lookup) == {"state": "retry"}
    lookup.assert_called_once_with(7)
```

```text
3 passed
```

`missing` 的含义是上游明确说没有这份文档。`retry` 表示这次连答案都没等到，暂时无法判断文档存不存在。此处只做标记，真正的重试由外层安排。即使代码不小心连查了两次，两次恰好又都拿到同名标题，最后一行调用检查也能发现这笔多花的请求成本。

判断用的是 `title is None`。返回空字符串仍会进入 `ok`。如果业务禁止空标题，应该在接收标题时明确校验。

## 没有参数可传时，patch 替换哪个名字

有时旧代码直接调用对象的方法。`patch.object(对象, "属性名", ...)` 可以在 `with` 范围内暂时换掉那个属性，`as` 右边的名字接住替身。离开这个范围后，原来的属性就会恢复。

下面的 `service` 和 `remote` 指向不同对象。初始化时，`service.lookup = remote.lookup` 把当时取到的方法保存下来。后面即使再换掉 `remote.lookup`，已保存的方法仍然可以用。

```python
from unittest.mock import patch


class Remote:
    def lookup(self, key):
        return f"原始标题 {key}"


class Service:
    def __init__(self, remote):
        self.lookup = remote.lookup

    def title(self, key):
        return self.lookup(key)


remote = Remote()
service = Service(remote)
with patch.object(remote, "lookup", return_value="替换远端"):
    print(service.title(7))
with patch.object(service, "lookup", return_value="替换本地") as stub:
    print(service.title(7))
    stub.assert_called_once_with(7)
print(service.title(7))
```

```text
原始标题 7
替换本地
原始标题 7
```

关键是业务函数执行时去哪里找这个名字。`title` 读的是 `self.lookup`，所以第二次替换才生效。模块也一样。`service.py` 用 `from remote import lookup` 之后直接调用 `lookup(7)`，通常就用 `patch("service.lookup")`。如果它通过 `import remote` 每次调用 `remote.lookup(7)`，才会在调用时从 `remote` 取属性。

## 用 MockTransport 检查实际发出的请求

前面的业务测试没有组装过 URL。即使实际查询函数把 `/docs/9` 写成 `/doc/9`，三个测试也全会通过。这次保留 HTTPX 客户端，让它真的拼出请求，只把最后的网络发送换掉。

[HTTPX](./httpx) 的 `MockTransport` 接受一个处理函数。客户端构造好请求后，把它交给这个函数。函数可以检查请求方法和路径，再返回响应或抛出异常。整个过程不访问外网。

下面是普通 Python 脚本，用到 `httpx`。`request=request` 把这次模拟的请求附在异常上。`raise ... from exc` 保留两层异常之间的关系，外层仍然能通过 `__cause__` 找到原始异常。

```python
import httpx


def slow(request):
    assert request.method == "GET"
    assert request.url.path == "/docs/9"
    raise httpx.ReadTimeout("没有读到文档", request=request)


def read(client):
    try:
        return client.get("/docs/9")
    except httpx.ReadTimeout as exc:
        raise TimeoutError("读取文档超时") from exc


with httpx.Client(base_url="https://demo.invalid", transport=httpx.MockTransport(slow)) as client:
    try:
        read(client)
    except TimeoutError as exc:
        print(type(exc).__name__, exc)
        print(type(exc.__cause__).__name__, exc.__cause__.request.url.path)
```

```text
TimeoutError 读取文档超时
ReadTimeout /docs/9
```

`httpx.ReadTimeout` 和 Python 内置 `TimeoutError` 属于两套异常。业务函数只认识后者，因此在查询函数里翻译一次。路径如果不对，`slow` 会先抛出 `AssertionError`，它会直接暴露出来。连接失败、权限错误也都有自己的处理方式，不能全都翻译成读超时。

::: details 完整调用链 · 404、超时、503、响应不合格分别去哪了

下面的普通脚本需要 `httpx` 和 Pydantic 2。先读一次成功路径。`simulate` 为当前场景创建客户端，内部的 `lookup` 记住这个客户端，让 `enrich` 仍然只传编号。`lookup_title` 发起 GET 请求，`handle` 收到请求后返回模拟响应。拿到响应后，`lookup_title` 才继续执行状态检查和字段校验。

这里的 `DocumentResponse` 要求 `title` 是字符串。`model_validate` 把返回的字典交给模型校验。失败时 `exc.errors()` 给出问题列表，`[0]` 取第一个问题，`["loc"][0]` 取它所在的第一个字段名。最外层捕获两类已知错误只是为了展示结果，`enrich` 本身仍让这些错误向外传。

<<< @/../examples/engineering/e13_transport.py [engineering/e13_transport.py]

```text
200 {'state': 'ok', 'title': '指南'} [('GET', '/docs/9')]
404 {'state': 'missing'} [('GET', '/docs/9')]
超时 {'state': 'retry'} [('GET', '/docs/9')]
503 HTTPStatusError 503 [('GET', '/docs/9')]
空值 ValidationError title [('GET', '/docs/9')]
```

| 收到的信号 | 在哪一步分流 | 最终含义 |
|---|---|---|
| 200 且有标题 | 校验后取出 `title` | 可直接使用 |
| 404 | 在 `raise_for_status()` 之前返回 `None` | 这个接口约定文档缺失 |
| 读取超时 | 请求还没返回响应，先抛出了异常 | 交给重试策略 |
| 503 | `raise_for_status()` 抛出状态错误 | 上游不可用，保留状态码 |
| 200 但 `title` 是 `null` | Pydantic 拒绝传入的 `None` | 响应内容有问题，不能推断文档不存在 |

右侧的列表每行都是一次 GET。五个场景独立执行，每个场景只有一条请求。这个例子验证了客户端怎样构造请求、业务怎样解释响应，真实连接和超时计时仍要靠[回环 HTTP 服务](./network)等集成测试来验证。
:::

## AsyncMock 怎样确认重读的是编号 2

前一章留下的疑问可以用 `AsyncMock` 回答。它适合代替需要 `await` 的异步函数。`side_effect` 还可以是一串排好顺序的结果，每次等待调用时取下一个，碰到异常对象就抛出。`await_args_list` 记录实际等待时的参数，`call(2)` 用来表示其中一次。

下面的 `test_replay.py` 用一个顺序循环表示单个消费者。`asyncio.run` 从普通测试函数运行异步流程，因此这里不依赖额外的 pytest 异步插件。

```python
import asyncio
from unittest.mock import AsyncMock, call


async def read_batch(ids, read):
    success = {}
    failed = []
    for key in ids:
        try:
            success[key] = await read(key)
        except TimeoutError:
            failed.append(key)
    return success, failed


def test_replay_only_failure():
    read = AsyncMock(side_effect=["标题 A", TimeoutError(), "标题 C", "标题 B"])

    async def scenario():
        first, failed = await read_batch([1, 2, 3], read)
        assert first == {1: "标题 A", 3: "标题 C"}
        assert failed == [2]
        retry, remaining = await read_batch(failed, read)
        assert retry == {2: "标题 B"}
        assert remaining == []

    asyncio.run(scenario())
    assert read.await_args_list == [call(1), call(2), call(3), call(2)]
```

```text
1 passed
```

第三次是编号 3，第四次才回到编号 2。最后一行同时检查了次数和顺序。配套工程的 `test_e12a_async.py` 用同样的思路验证了[有界队列](./queue)中只开一个消费者的情形。多个消费者并发时，完成顺序未必固定。这时可以按编号记录次数，[异步导入器](./replay)里会看到完整做法。

有些失败与外部服务无关。下一章[用 PyCharm 定位导入故障](./debug)，从两个看起来完全相同的标题里找到隐藏的区别。

延伸阅读 · [Mock、patch 与 AsyncMock](https://docs.python.org/zh-cn/3.12/library/unittest.mock.html) · [HTTPX 模拟传输](https://www.python-httpx.org/advanced/transports/#mock-transports) · [HTTPX 异常类型](https://www.python-httpx.org/exceptions/)
