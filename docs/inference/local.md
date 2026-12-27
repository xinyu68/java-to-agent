# 在本机加载模型并验证聊天接口

应用拿到一个本机地址，怎样确认那边运行的是模型、协议回放，还是只有一个能返回 200 的路由？先查加载来源，再发一个确定的问题，最后比对普通与流式响应。

## 无权重也能跑的路径

PyCharm 运行 `verify_inference.py`。它使用空闲回环端口，先发健康检查，再读模型列表，分别发送普通请求和流式请求。结束后自己关闭服务。这里的固定回答专门用来排查接口。

```text [离线协议回放]
{'ready': True, 'model': 'lab-replay', 'source': 'fixture'}
lab-replay
本地回放完成 None
404
422
422
配置估算 1244160 1566720
```

`None` 表示没有实模用量。404 是故意请求未加载的模型。两个 422 分别是输出上限为零、输入和输出合计超过教学预算。最后一行只是尺寸公式的结果，没有执行模型。

## 想在浏览器或另一个服务里访问

1. 在 PyCharm 运行 `main_inference.py`，保持这个运行窗口打开。默认使用回放。若已按[上一节](./files)准备了权重，在这个文件的运行配置设置 `LAB_MODEL_DIR` 和 `LAB_VARIANT`，重启才会生效。
2. 浏览器访问 `http://127.0.0.1:8040/health`。要看接口列表，打开同一端口的 `/docs`。显示 `source=onnx-cpu` 才是本项目实际加载了 CPU 模型。
3. 另一个 PyCharm 运行配置打开 `try_local_provider.py`，指定 `LAB_PROVIDER=workshop`，`LAB_MODEL` 填健康检查返回的模型名。运行后可以看到完整回答。结束时停止主服务。

```text [两次独立启动，均已在本机通过 HTTP 调用]
lab-smol-int8   onnx-cpu   The capital of France is Paris.
lab-smol-q4     onnx-cpu   The capital of France is Paris.
```

固定端口的配置用于交互，自动验证和计时脚本使用临时端口，调用的是同一个应用工厂。服务仅供本机教学，未提供公网认证、业务权限、多用户队列和生产容量控制。

## 模型在什么时候加载

<<< @/../examples/inference_lab/engine.py#load [Local.__init__ · 真实 CPU 路径]

`InferenceSession` 可以理解为已经载入计算图、准备接受输入的执行对象。这里在服务启动前创建一次并明确使用 CPU。权重校验或模型加载失败时服务不会伪装成已就绪。两次请求可以共享同一个执行对象，但每次生成都会建立自己的缓存。接口细节见 [ONNX Runtime Python API](https://onnxruntime.ai/docs/api/python/api_summary.html)。

### 一轮生成怎样变成下一轮输入

第一次把完整提示填进 `input_ids`。`attention_mask` 描述可见的全部位置，`position_ids` 描述这轮新输入的位置。缓存有 30 层，每层一份 key 一份 value，形状的第三个维度开始时是 0。以下是已经按这一份导出的输入输出顺序核对过的代码。

::: details 展开 27 个输入位置到逐次生成的循环
<<< @/../examples/inference_lab/engine.py#infer [inference_lab/engine.py · Local.generate]
:::

模型返回的 `logits` 为每个位置给出一行候选分数。`logits[0, -1]` 取唯一一条序列的最后一个位置，`argmax()` 选最大项。下一轮只喂这个新编号，缓存用刚才返回的 60 个张量。解码器等收到可显示的文字再发出一段，所以正文片段数不能通用地当作 token 数。

## 对外兼容到哪一步

<<< @/../examples/inference_lab/service.py#request [service.py · 请求校验]

当前只接受一个 user 消息、模型名、1 至 48 的 `max_tokens` 和可选 `stream`。最多 512 个输入与预留输出位置，这是教学程序的限制。回放只按字符检查预算，实模按分词后的位置检查。额外的工具、采样参数和多轮消息都会被拒绝。

```json
{
  "model": "lab-smol-int8",
  "messages": [{"role": "user", "content": "What is the capital of France?"}],
  "max_tokens": 16,
  "stream": true
}
```

普通结果从 `choices[0].message.content` 取正文。流式时读取 `choices[0].delta.content`，最后一帧另有完成原因和实验字段，后面跟 `[DONE]`。只检查健康接口，不能证明流式终止、模型名和实际生成都能工作。

**服务接入与验证 · 04 / 8** · [本篇目录](../catalog#inference) · [运行与复现](../reference#inference) · [下载示例工程](/workshop.zip)
