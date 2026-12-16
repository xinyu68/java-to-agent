# SSE 流式响应

想让读者先看到知识库的第一条结果，后面的检索或模型生成可以边完成边发送。Server-Sent Events 使用一个长 HTTP 响应，由服务端向客户端发送多条有边界的事件。

## 从 yield 到网络事件

本课程安装的 FastAPI 版本带 `fastapi.sse` 模块。打开 `web/f17_sse.py`，运行后会在控制台看到事件的原始文本。若旧环境找不到该模块，检查[实际依赖版本](../engineering/dependencies)。

<<< @/../examples/web/f17_sse.py [web/f17_sse.py]

普通 `return` 一次结束函数。异步生成器的 `yield` 每次交出一个事件。`event` 供客户端区分消息种类，`id` 标识事件位置，`data` 会按 JSON 编码，空行分隔两条事件。这里最后一个 `done` 由我们自己的协议定义。

```text
event: chunk
data: {"text": "\u627e\u5230"}
id: 1

```

控制台里的 `\u627e\u5230` 是 JSON 对“找到”的 Unicode 转义。对 `data:` 后面的内容调用 `json.loads` 就能还原中文。字段顺序可以不同。客户端应按字段名和空行处理，直接按网络分块边界拆字符串可能截断一条事件。

浏览器原生 EventSource 使用 GET，且不方便设置自定义 Authorization 头。需要正文或认证头时，可以改用支持流式响应的 HTTP 客户端。

## 如何确认真的是逐段返回

TestClient 适合断言事件内容和结束标记，可能缓冲到流结束。要观察时间，仿照第 2 章用 Uvicorn 启动此 app，把间隔临时改成一秒，在 PyCharm 新文件用下面的客户端观察。若所有事件同时出现，再检查代理缓冲和上游是否先拼接了完整结果。

```python
import httpx

with httpx.stream("GET", "http://127.0.0.1:8000/events") as response:
    for line in response.iter_lines():
        if line.startswith("data:"):
            print(line, flush=True)
```

## 自己动手

加入一段“。”，让 done 的 total 随列表变化。客户端还应检查什么？

::: details 展开参考解法与验收结果
先定义 `words = ["找到", "两篇", "文档", "。"]`，用 `enumerate(words, 1)` 迭代，结束事件使用 `len(words)`。同步修改测试，要求收到 4 个 chunk、1 个 done，并检查最后一个事件为 done。连接提前断开时，不要把部分结果当成完整成功。
:::

延伸阅读 · [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/)
