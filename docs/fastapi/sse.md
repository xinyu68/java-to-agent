# SSE 流式响应

想让读者先看到知识库的第一条结果，后面的检索或模型生成可以边完成边发送。Server-Sent Events 使用一个长 HTTP 响应，由服务端向客户端发送多条有边界的事件。

## 从 yield 到网络事件

本书示例使用的 FastAPI 0.139.2 带 `fastapi.sse` 模块。一次 `GET /events` 会得到连续四条事件。若旧环境找不到该模块，检查[实际依赖版本](../engineering/dependencies)。

<<< @/../examples/web/f17_sse.py [web/f17_sse.py]

普通 `return` 一次结束函数。异步生成器的 `yield` 每次交出一个事件。`event` 供客户端区分消息种类，`id` 标识事件位置，`data` 会按 JSON 编码，空行分隔两条事件。这里最后一个 `done` 由我们自己的协议定义。

```text
event: chunk
data: {"text": "\u627e\u5230"}
id: 1

```

控制台里的 `\u627e\u5230` 是 JSON 对“找到”的 Unicode 转义。对 `data:` 后面的内容调用 `json.loads` 就能还原中文。字段顺序可以不同。客户端应按字段名和空行处理，直接按网络分块边界拆字符串可能截断一条事件。

## 客户端怎样拼出一句话

把每条消息的 `data` 解码后，客户端按事件类型决定追加文本还是核对总数。

| 收到的事件 | 解码后的数据 | 此时屏幕上显示 |
|---|---|---|
| chunk，编号 1 | `{"text":"找到"}` | 找到 |
| chunk，编号 2 | `{"text":"两篇"}` | 找到两篇 |
| chunk，编号 3 | `{"text":"文档"}` | 找到两篇文档 |
| done | `{"total":3}` | 找到两篇文档，标记完成 |

`total` 统计三条内容事件，和字符数、网络包数都没有固定关系。

浏览器原生 EventSource 使用 GET，且不方便设置自定义 Authorization 头。需要正文或认证头时，可以改用支持流式响应的 HTTP 客户端。

## 如何确认真的是逐段返回

TestClient 适合断言事件内容和结束标记，可能缓冲到流结束。要观察时间，在 PyCharm 新文件中复制本页从 `import asyncio` 到最后一个 `yield` 的服务代码，把间隔临时改成一秒。用下面这段代替 `with TestClient(...)` 及其后的测试，右键运行作为服务端。

```python
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
```

再在另一个文件运行这个客户端。前三个 `data:` 大约每秒打印一行，最后的统计紧跟第三个片段。若所有事件同时出现，再检查代理缓冲和上游是否先拼接了完整结果。

```python
import httpx

with httpx.stream("GET", "http://127.0.0.1:8000/events") as response:
    for line in response.iter_lines():
        if line.startswith("data:"):
            print(line, flush=True)
```

::: details 自测 · 已显示“找到两篇文档”，连接却在 done 之前断开，能标成完成吗？
按本例的协议还不能。客户端要保留已显示的文本并提示中断，只有读到结束事件且计数一致才标记完成。即便有事件编号，重连后能否补发还取决于服务端是否保存了事件。
:::

## 自己动手

在 PyCharm 先运行 `f17_sse.py` 核对事件内容，再按上面的双文件实验看抵达时间。实验后用 Stop 关闭占用 8000 端口的进程。

加入一段“。”，让 done 的 total 随列表变化。客户端还应检查什么？

::: details 展开参考解法与验收结果
先定义 `words = ["找到", "两篇", "文档", "。"]`，用 `enumerate(words, 1)` 迭代，结束事件使用 `len(words)`。同步修改测试，要求收到 4 个 chunk、1 个 done，并检查最后一个事件为 done。连接提前断开时，不要把部分结果当成完整成功。
:::

延伸阅读 · [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/)
