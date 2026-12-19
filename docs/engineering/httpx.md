# HTTPX 请求与超时

Agent 查询业务系统时，连接超时、资源不存在、返回体缺字段会引发不同的处理动作。把 HTTP 请求收在一个边界函数里，上层就不必到处解析状态码。

## 先用本地替身看一次请求

示例使用 `httpx.MockTransport`。它把真正组装好的请求交给一个本地函数，后者直接返回 HTTP 响应。示例域名不会被实际访问。第一轮调用等价于发送下方请求，服务端会返回页码和命中的条目。

```http
POST /search?page=1 HTTP/1.1
Content-Type: application/json

{"query":"接口"}
```

```json
{"items":["接口"],"page":"1"}
```

查询参数从 URL 读出，页码是字符串。`search` 只返回 `items`，调用方得到的列表中没有页码。

<<< @/../examples/engineering/e08_httpx.py [engineering/e08_httpx.py]

## 按三层处理失败

1. **请求没拿到响应。** `httpx.TimeoutException` 包括连接、读取、写入和等待连接池等超时。`timeout=3.0` 设置相应阶段的超时，它不能保证整次业务一定在三秒内结束。
2. **拿到失败状态。** `raise_for_status()` 会针对非成功响应抛 `HTTPStatusError`。如果协议约定 404 表示文档不存在，可先单独返回 `None`。对 401 先排查凭证。对写入操作重试前先确认幂等性。
3. **返回内容不符合契约。** `response.json()` 只负责解析。格式损坏时需要记录解析失败，结构错误可交给 `model_validate` 处理。

`params=` 生成 URL 查询串，`json=` 负责编码 JSON 请求体，`headers=` 设置请求头。请求多个资源时用同一个 Client 复用连接池，并用 `with` 关闭资源。接真实接口时保留 `search`，替换构建 Client 的配置。

## 把三个结果放在同一张表里

| 输入 | 在哪里中断 | 调用者看到什么 |
|---|---|---|
| 接口 | 正常读取 `items` | `['接口']` |
| 慢 | `client.post` 内抛读取超时 | `请求超时` |
| 故障 | 已有响应，`raise_for_status` 抛异常 | `状态码 503` |

“慢”会立刻结束，因为替身主动抛出异常。这里验证的是调用方如何处理超时，没有测试真实网络需要等待多久。

## 相同的请求换成异步客户端

下面是只保留成功分支的独立脚本。先找异步上下文 `async with` 和等待响应的 `await`，后面的协程章节会解释事件循环。

```python
import asyncio
import json

import httpx


def simulate(request: httpx.Request) -> httpx.Response:
    term = json.loads(request.content)["query"]
    return httpx.Response(200, json={"items": [term], "page": request.url.params["page"]})


async def main():
    transport = httpx.MockTransport(simulate)
    async with httpx.AsyncClient(
        base_url="https://demo.invalid", transport=transport, timeout=3
    ) as client:
        response = await client.post("/search", params={"page": 2}, json={"query": "索引"})
        response.raise_for_status()
        print(response.json())


asyncio.run(main())
```

结果是 `{'items': ['索引'], 'page': '2'}`。这里等待发送与接收请求，普通响应体已经被读取，`response.json()` 直接解析内存里的内容，不加 `await`。

## 在本机制造一次连接池耗尽

[网络基础](./network)中的服务支持 HTTP/1.1。现在把连接池缩至一条连接，让第一个请求停在收到响应头、尚未读取响应体的位置。在 PyCharm 直接运行下面的文件，不需要先启动服务。

<<< @/../examples/engineering/e08a_pool.py [engineering/e08a_pool.py]

```text
等待连接池超时
{"title": "接口"}
404
```

`max_connections=1` 限制池中连接总数，`max_keepalive_connections=1` 限制能保留的空闲连接。第一次查 99 时，连接仍归流式响应使用，等待 50 毫秒也拿不到，服务端没有收到这次查询。消费完响应体后，连接才有机会被复用。再次查 99 能得到真实的 404。

| 异常 | 正在等待 | 优先检查 |
|---|---|---|
| PoolTimeout | 本地连接池分配连接 | 并发量、流式响应是否关闭 |
| ConnectTimeout | 建立连接 | 目标、网络与代理可达性 |
| WriteTimeout | 发送下一块请求数据 | 上传大小、对方是否还在读取 |
| ReadTimeout | 接收下一块响应数据 | 首字节及后续分块的间隔 |

读超时约束等待下一块数据的时间。上游每秒吐一点内容，可能一直不触发 3 秒读超时。需要端到端期限时再加[总预算](./bounds)。

### 迁移到真实服务

- 复用同一个 Client，在服务退出时关闭。异步服务对应 AsyncClient 和 `async with client.stream(...)`。示例拼接短文本只为显示结果，长流要边读边处理。一块字节未必对应一条消息。
- HTTPX 默认会读取环境中的代理和证书配置。本机实验显式用 `trust_env=False` 隔离环境。企业网络要核对 `HTTP_PROXY`、`HTTPS_PROXY`、`NO_PROXY` 和证书来源，保留证书校验。

::: details 实验 · 将第一次查 99 移到读取完整响应体之后
第一条“等待连接池超时”消失。提前退出流时也要离开上下文释放占用，但未读完的 HTTP/1.1 连接可能被关闭，下一次请求需要重新建连。
:::

[超时分类](https://www.python-httpx.org/advanced/timeouts/) · [连接池限制](https://www.python-httpx.org/advanced/resource-limits/) · [环境变量](https://www.python-httpx.org/environment_variables/)

::: details 自测 · 删掉 raise_for_status()，“故障”会进入哪个分支？
503 响应体可以解析为字典，但只有 `detail`。读取 `["items"]` 时会抛出 `KeyError`，外层两个异常分支都接不住。错误会被误判为缺字段，丢失最有用的状态语义。
:::

## 自己动手

在 PyCharm 调试 `e08_httpx.py`，给 `simulate` 打断点。展开 `request.url` 和 `request.content`，核对 URL 与请求体各自携带的参数。

新增 `"空"` 输入，模拟服务器返回 `{"items": []}`。再删除 `items` 字段，观察两种结果是否应该相同。

::: details 展开参考解法与验收结果
空数组是合法的“没有匹配”。缺少键会引发 `KeyError`，表示上游契约发生变化。可以使用带 `items: list[str]` 必填字段的 Pydantic 模型，将第二种结果变成结构清晰的校验错误。
:::

延伸阅读 · [HTTPX 传输层与 MockTransport](https://www.python-httpx.org/advanced/transports/) · [超时类型](https://www.python-httpx.org/advanced/timeouts/)
