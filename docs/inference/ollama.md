# 已有 Ollama 服务怎么接入

同事说“我已经有 Ollama 了，能直接把 Java 或 Python 客户端地址改过去吗？”先看请求协议。Ollama 原生聊天和它提供的兼容入口都能返回文字，但字段位置和流式分帧不完全一样。

这页引用官方文档，客户端用内存 HTTP 回包验证。**本次没有启动 Ollama 服务。** 需要实际测量时，先确认运行的是本机已准备好的模型，避免调用外部服务或产生费用。

## 第一步，确认服务里有哪些模型

Ollama 的本机常用地址是 `http://127.0.0.1:11434`。已有服务时，可用浏览器查看 `/api/tags`。它列出本地模型信息，名称要保留完整标签。能列出模型不代表模型已经在内存中，也不能证明能在当前机器上成功生成。

```json
{
  "models": [{"name": "demo:local"}]
}
```

`demo:local` 是用于讲字段位置的虚构名称。实际请求从自己的服务列表里选择。若未找到模型，示例先返回错误，生成请求数仍为零。接口说明见 [Ollama 模型列表](https://docs.ollama.com/api/tags)。

## 第二步，用最短的非流式请求探路

<<< @/../examples/try_local_provider.py#ollama [try_local_provider.py · 原生协议]

这里的 `client` 已经绑定本机服务地址。`stream=False` 让响应成为一份完整 JSON。先检查 HTTP 状态，再检查完成标记和正文。可选的计数在不存在时保留空值。

| 观察到什么 | 先核对什么 |
|---|---|
| 建连失败 | 是否已启动、端口和监听地址是否一致 |
| 列表里没有模型 | 完整名称与标签，是否误连另一个实例 |
| 列表有，首个请求很慢 | 模型加载耗时、可用资源和首次请求开销 |
| 开启流式后 JSON 解析报错 | 是否把多条逐行 JSON 当成一个 JSON 文档 |
| 返回 200，消息为空 | 完成原因、模型是否支持所需协议、是否提取对了字段 |

原生聊天的 `eval_count` 表示生成 token 数，`eval_duration` 的单位为纳秒。假设生成 12 个、耗时 600 000 000 纳秒，则生成阶段为 `12 ÷ 0.6 = 20` token/s。这是算例，不包括请求前排队、输入处理和网络。具体字段见 [Ollama Chat API](https://docs.ollama.com/api/chat)。

## 第三步，决定保留哪个客户端

| 对比 | 原生 `/api/chat` | 兼容 `/v1/chat/completions` |
|---|---|---|
| 普通正文 | `message.content` | `choices[0].message.content` |
| 常用输出上限 | `options.num_predict` | 在支持时使用 `max_tokens` |
| 流式处理 | 按行读取增量 JSON | 按 SSE 事件与客户端约定读取 |
| 适合观察 | 加载、提示计算和生成阶段 | 复用已有聊天请求和解析逻辑 |

兼容范围应逐项对照 [Ollama 兼容接口文档](https://docs.ollama.com/openai)。当前聊天能返回，不能据此承诺你的工具调用、结构化输出、图片和取消都已兼容。应用侧可参考[第四篇的多模型适配](../llm/adapters)。

`try_local_provider.py` 默认回放时输出 `协议回放 ('演示回答', None, None) 演示回答`。若确有本机 Ollama 服务，才在该脚本运行配置设置 `LAB_PROVIDER=ollama`，`LAB_MODEL` 填本机已有的完整名称。它仅访问回环端口，不自动拉取任何模型。

**服务接入与验证 · 05 / 8** · [本篇目录](../catalog#inference) · [运行与复现](../reference#inference) · [下载示例工程](/workshop.zip)
