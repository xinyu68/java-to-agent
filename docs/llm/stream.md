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

只看一段文本。`prefix` 是四条记录共有的开头，先收到“接口”，再收到“支持”。`tail` 是各自的结尾。`prefix + tail` 连接两个事件列表，`print(*consume(...))` 把返回的状态和正文分别打印出来。这里用短名称代替完整事件名。

<<< @/../examples/labs/l14_stream.py [labs/l14_stream.py]

```text
完成 接口支持
中断 接口支持
失败 接口支持
校验失败 接口支持
```

第二组只收到了增量，连明确的失败原因也没有。第三组收到了失败事件。第四组能从最终文本发现漏掉了一段。这四条路径的界面都可能已经显示相同文字，后台状态却不同。

## 接入 SDK 时该读什么

下面回放第二种情况。即使服务返回 HTTP 200，后续也可能只收到两截文字。`partial_reply` 把两条事件编码成 SSE 后就结束，刻意不发送 `response.completed`。`offline_client` 把这份本地回包交给 SDK，过程不需要密钥。示例可放在[配套工程](../reference#llm)根目录运行。

读 `main` 时分三步看。`await` 等到流对象，`async with` 管理连接的关闭，`async for` 逐条取事件。循环结束仅表示没有下一条可读。

```python [partial_stream.py · 离线回放]
import asyncio

import httpx2
from qa.offline import event, offline_client


def partial_reply(request):
    body = ""
    for index, word in enumerate(["接口", "支持"]):
        body += event("output_text.delta", index, delta=word,
                      item_id="msg_1", output_index=0, content_index=0, logprobs=[])
    return httpx2.Response(200, headers={"Content-Type": "text/event-stream"},
                           content=body.encode())


async def main():
    async with offline_client(partial_reply) as client:
        stream = await client.responses.create(
            model="demo", input="接口支持分页吗？", stream=True
        )
        async with stream:
            async for item in stream:
                if item.type == "response.output_text.delta":
                    print(item.delta, end="", flush=True)
                elif item.type == "response.completed":
                    print("（收到完成事件）")
                    return
        print("（未收到完成事件）")


asyncio.run(main())
```

```text
接口支持（未收到完成事件）
```

`end=""` 让两次输出接在同一行，`flush=True` 让刚收到的文字尽快显示。只有收到完成事件，才会走到 `return`。这里两次都只看见增量，最后一行就打印了中断提示。真实服务还要区分失败和拒答，并校验最终正文，完整处理见[综合实战](./workshop)。

如果允许并行输出，需按照项目编号和内容索引分别累积。工具参数的增量也可能只有半个 JSON，应等参数完整、通过校验后才执行。不要把这类事件直接转发给用户。

::: details 收到 response.output_text.done 就可以认定整个任务成功了吗？
不能。这只意味着一个文本部分结束。还要等响应的终态并确认任务无需继续调用工具，内容完整且业务检查通过。
:::

::: details 服务收到回调两次，怎样判断是不是重复文字？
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

`qa/answer.py` 的 `response.completed` 分支还会校验最终文字。本例只允许单一文本答案，逐段拼接后与最终 `output_text` 对照，差异会触发失败。若打算支持交错到达的多项输出，先按原始索引重建，再对照最终对象。

::: details 上游发完一段后直接结束，应用怎么处理
`tests/test_qa.py` 的 `test_partial_is_not_success` 用 eof 模拟没有终态的流。应用把它转换为 chunk 和 failed，缺少 done，普通接口返回 502。网络读完只能证明没有更多字节可读。
:::

## 已经收到四个字，为什么界面出现了八个字

两次增量分别是“接口”和“支持”，随后 `output_text.done` 报告这个内容块的全文“接口支持”。若对三次事件都做追加，界面就变成“接口支持接口支持”。正确做法是只追加增量，把全文用于核对，到整个响应完成才确认成功。

**流式输出与异步处理** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [流式事件](https://developers.openai.com/api/docs/guides/streaming-responses) · [OpenAI Python SDK](https://github.com/openai/openai-python)
