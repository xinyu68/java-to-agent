# 读懂模型的流式事件

屏幕上已经出现“接口支持”，下一段可能是“分页。”，也可能紧接着网络断开。此时系统能否记录一次成功？先认识模型发给应用的事件。

## 四层边界

网络读到的一块字节可能只含半个汉字，也可能包含几个事件。SSE 用空行分隔事件。模型协议再用事件类型区分新增文本、工具参数和完成状态。最后应用把其中一部分整理成浏览器要显示的内容。一次屏幕刷新对应的字符数也不能用来计算 Token。

| Responses 事件 | 处理方法 |
|---|---|
| `response.created` | 记录开始，可以关联响应编号 |
| `response.output_text.delta` | 将新增文字追加到当前内容 |
| `response.output_text.done` | 一个文本部分结束，避免把完整文本再次拼上去 |
| `response.completed` | 检查响应状态、拒答、文本和本次目标 |
| `response.failed`、`response.incomplete` 或 `error` | 记录原因，中止成功路径 |

## 比较四段简化的事件记录

这里只模拟单条文本回答，用短名称代替完整事件名。

<<< @/../examples/labs/l14_stream.py [labs/l14_stream.py]

```text
完成 接口支持
中断 接口支持
失败 接口支持
校验失败 接口支持
```

第二组只收到了增量，连明确的失败原因也没有。第三组收到了失败事件。第四组能从最终文本发现漏掉了一段。这四条路径的界面都可能已经显示相同文字，后台状态却不同。

## 接入 SDK 时该读什么

下面的片段用于已有的异步客户端。`stream=True` 返回可异步迭代的事件流。离开上下文时关闭流，避免客户端取消后长时间占用连接。

```python
stream = await client.responses.create(model=model, input=question, stream=True)
async with stream:
    async for event in stream:
        if event.type == "response.output_text.delta":
            print(event.delta, end="", flush=True)
```

这段代码只展示如何看到增量。完整状态检查见 [综合实战](./workshop)。如果允许并行输出，需按照项目编号和内容索引分别累积。工具参数的增量也可能只有半个 JSON，应等参数完整、通过校验后才执行。不要把这类事件直接转发给用户。

::: details 自测 · 收到 response.output_text.done 就可以认定整个任务成功了吗？
不能。这只意味着一个文本部分结束。还要等响应的终态并确认任务无需继续调用工具，内容完整且业务检查通过。
:::

::: details 面试追问 · 服务收到回调两次，怎样判断是不是重复文字？
文本可能本来就重复，不应按内容去重。优先检查响应标识、事件序号、输出项和内容索引。对协议不提供稳定编号的情况，不能承诺无缝续传。
:::

## 终止条件要绑定具体输出

看一段缩短的事件轨迹。第一行是消息中的文字，第二行只结束这段文字，第三行才宣告整个响应状态。

```text [同一 response 的三个事件]
output_text.delta  output_index=0 content_index=0  "支持分"
output_text.done   output_index=0 content_index=0  "支持分"
response.incomplete  reason=max_output_tokens
```

界面可以暂显“支持分”，最后必须标为未完成。第二行带完整片段，若当作增量再追加，界面会重复。流中若有多项输出，至少按响应 ID、输出项和内容索引分开缓冲。工具参数增量进入对应调用的缓冲区，结束并完成参数校验之前不执行。

在 `qa/answer.py` 中找到 `response.completed` 分支。本例只允许单一文本答案，逐段拼接后与最终 `output_text` 对照，差异会触发失败。若打算支持交错到达的多项输出，先按原始索引重建，再对照最终对象。

::: details 故障演练 · 模拟流只发一段然后正常关闭 TCP
运行 `tests/test_qa.py` 的 test_partial_is_not_success，选 eof。预期流式结果中有 chunk 和 failed，缺少 done，普通接口返回 502。网络读完只能证明没有更多字节可读。
:::

## 自己动手

在 PyCharm 中运行 `labs/l14_stream.py`。给 prefix 后面加一个 text_done，内容是已经拼好的“接口支持”。让它再跟一个 completed。试试把 text_done 也当增量会怎样。

::: details 展开参考解法与验收结果
原逻辑忽略 text_done，结果正常。若把两者都追加，拼接成“接口支持接口支持”，最终对比失败。保留这个反例，防止改动事件处理器时重复显示。
:::

**流式输出与异步处理** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [流式事件](https://developers.openai.com/api/docs/guides/streaming-responses) · [OpenAI Python SDK](https://github.com/openai/openai-python)
