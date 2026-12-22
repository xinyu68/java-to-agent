# 多模型 API 适配器与兼容性实战

把问答服务从 Responses 切到 Chat Completions 后，接口返回 200，页面却一直显示“资料不足”。日志里有一条 `tool_calls`。原来模型请后端读文档，程序只看了 `message.content`。再接入 Claude Messages 时，工具参数直接变成了对象。

本章用同一句“请调用 read_document 读取我选中的文档 7”走三条 HTTP 路径。目标是**准确判断模型要求的下一步**。暂时不执行工具，读库权限和回填会在[工具调用](./tools)与[完整问答服务](./workshop)中处理。

## 先定业务能理解的结果

在 Java 里可以让三个 HTTP 客户端实现同一个接口，对外返回统一的记录对象。Python 同样可以把协议差异收在边界上。下面这个对象只保留本实验用得上的信息。`dataclass` 来自标准库 `dataclasses`，`frozen=True` 可以防止直接改写字段。

<<< @/../examples/model_lab/providers.py#result [model_lab/providers.py]

- `text` 表示有可用正文。`tool` 表示模型提出了一个已通过本地参数检查的请求，服务此时还没有答案。
- `refusal` 是明确拒答信号。普通正文中的“资料不足”依然记为正文。`incomplete` 表示终态不符合本任务要求。`interrupted` 表示正常完成之前流就断了。
- `tokens` 依次保存接口报告的输入、输出两个计数。缺少任一个就记为 `None`，两项都明确为 0 才能记 `(0, 0)`。不同服务的分词、缓存读写和用量归类会有差别，不能直接按这两个数结账。
- 格式损坏、未知工具或参数越界会抛出异常，保留给调用方排查。HTTP 非成功响应由 `raise_for_status()` 拦截。

## 先读懂一份 Chat 正文和一份 Chat 调用

在 PyCharm 新建 `chat_result.py`。下面只用标准库，把一份合成回包从外往里拆。这个观察函数只展示原始字段，还不授权执行。先看 `choices` 里有几个候选，再看结束原因和该候选的消息类型。

```python
import json

plain = {"choices": [{"finish_reason": "stop", "message": {"content": "已收到"}}]}
tool = {"id": "c7", "type": "function",
        "function": {"name": "read_document", "arguments": '{"doc_id":7}'}}
action = {"choices": [{"finish_reason": "tool_calls",
                       "message": {"content": None, "tool_calls": [tool]}}]}


def inspect_chat(body):
    choice, = body["choices"]
    msg = choice["message"]
    if msg.get("refusal"):
        return "拒答"
    if choice["finish_reason"] == "stop" and not msg.get("tool_calls"):
        return msg.get("content") or "缺少文本"
    if choice["finish_reason"] != "tool_calls" or not msg.get("tool_calls"):
        return "未完成"
    call, = msg["tool_calls"]
    args = json.loads(call["function"]["arguments"])
    return call["id"], call["function"]["name"], args["doc_id"]


print(inspect_chat(plain))
print(inspect_chat(action))
```

第一份正文是“已收到”。第二份 `content` 为空，结果却是 `('c7', 'read_document', 7)`。`arguments` 在消息里是一段 JSON 字符串，解码后才能用 `doc_id` 取整数。把工具包的 `finish_reason` 改成 `length`，函数会在解析参数前返回“未完成”。把候选复制成两份，单元素解包会抛出 `ValueError`，防止默认只用第一份。

完成这一组再看三协议映射。暂时不学流式输出的读者可以跳过后面的文字流探针，读完[事件章](./stream)后再用它复验断流。

## 一份输入怎样翻成三种请求

本次只公开一个工具。模型看到的 `doc_id` 是待核对的参数。用户身份、租户及允许访问的文档范围由服务端取得。下面是可以在空 Python 文件中使用的精简定义。配套工程通过 `qa/protocol.py` 中的 Pydantic 模型生成同样的字段约束。

```python
READ = {
    "type": "function", "name": "read_document", "strict": True,
    "description": "读取用户本次指定的一篇文档。原样传入 doc_id。",
    "parameters": {
        "type": "object", "properties": {"doc_id": {"type": "integer"}},
        "required": ["doc_id"], "additionalProperties": False,
    },
}
```

把上面的定义和下面的函数放在同一文件。在末尾打印 `payload("chat", "demo", "读文档 7")["tools"][0]["function"]["name"]`，应得到 `read_document`。这一步只生成字典，没有发请求。

<<< @/../examples/model_lab/providers.py#request [model_lab/providers.py]

| 协议 | POST 路径 | 这一步最容易错在哪 |
|---|---|---|
| Responses | `/v1/responses` | 函数名和参数在工具顶层，消息列表放入 `input` |
| Chat Completions | `/v1/chat/completions` | 函数定义多包一层 `function`，列表放入 `messages` |
| Claude Messages | `/v1/messages` | 参数放入 `input_schema`，显式传 `max_tokens`，不转发 OpenAI 的 `store` |

前两条发往 `api.openai.com`，使用 Bearer 身份头。第三条发往 `api.anthropic.com`，本例使用 `x-api-key` 和 `anthropic-version: 2026-10-21`。地址固定，切换时重新选取该服务自己的密钥。应用若要对接更多服务，可以把这三个分支拆成三个实现，并用下面的同一套验收题约束行为。

## 拆开一次函数请求

下面截取每份回包中和工具有关的部分。先在纸上圈出配对编号，再找业务编号。

```json [三个独立的工具片段]
[
  {"type":"function_call","call_id":"c7","name":"read_document","arguments":"{\"doc_id\":7}"},
  {"type":"function","id":"c7","function":{"name":"read_document","arguments":"{\"doc_id\":7}"}},
  {"type":"tool_use","id":"c7","name":"read_document","input":{"doc_id":7}}
]
```

第一项在 Responses 的 `output` 中，前面还可能有推理项目。第二项来自 Chat 的 `choices[0].message.tool_calls`。第三项来自 Claude 的 `content`。三个 `c7` 只是为了便于比较而取的示例值，实际请求分别保留自己的原始编号。

前两种 `arguments` 都要再解析一次 JSON，第三种 `input` 已是字典。可以把上面的 JSON 数组原样放进 Python 的原始三引号字符串 `r'''...'''`，保留反斜线，然后逐层取值。下面只展开两个协议，便于观察两个字段的类型。

```python
import json

chat = {"id": "c7", "function": {"name": "read_document", "arguments": '{"doc_id":7}'}}
claude = {"id": "c7", "name": "read_document", "input": {"doc_id": 7}}
raw = chat["function"]["arguments"]
print(type(raw).__name__, type(claude["input"]).__name__)
print(json.loads(raw) == claude["input"])
```

输出第一行 `str dict`，第二行 `True`。如果对两者都执行 `json.loads`，处理到字典就会抛出 `TypeError`。

将每一项整理成 `(配对编号, 工具名, 原始参数)` 后，交给同一个检查函数。这里的 `ReadArgs` 只有一个严格整数 `doc_id`，禁止额外字段。传入的 `expected_id=7` 来自用户本次选择。

<<< @/../examples/model_lab/providers.py#read [model_lab/providers.py]

若收到 `{"doc_id":"7"}`，严格类型校验失败。若收到 `{"doc_id":8}`，类型正确但文档范围不符。若收到两次调用，本例直接拒绝，避免只执行第一条造成误解。即使三项都通过，实际查询仍需在数据库按当前用户校验可见性。扩展到并行调用时要为每个请求保留关联编号。

## 给两个合法调用各改一个字段

假设迁移时 Chat 的工具名、参数和调用编号都能读出来，偶尔却对截断的结果执行了查询。问题可能出在适配顺序。Java 里常先构造一个公共 DTO，再交给业务服务。这里要把能否执行也纳入映射，服务拿到 `incomplete` 时不应再看见待执行编号。

| 原生调用位置 | 正常结束 | 人为改动 | 预期公共结果 |
|---|---|---|---|
| Chat 的 `choices[0].message.tool_calls[0]` | `tool_calls` | `finish_reason=length` | `incomplete` |
| Messages 的 `content` 中的 `tool_use` | `tool_use` | `stop_reason=max_tokens` | `incomplete` |

在配套工程根目录新建 `compare_stop.py`。每次循环只动终止原因，其他字段保持不变。两个协议正常时都要得到 `tool c7 7`，改动后调用编号为空字符串、文档编号为 `None`。没有电脑时按表逐行推演，原始工具并没有从回包消失。

```python
from model_lab.providers import parse
from model_lab.replay import packet

for api in ("chat", "anthropic"):
    body = packet(api, "tool")
    ok = parse(api, body)
    print(ok.state, ok.call_id, ok.doc_id)
    if api == "chat":
        body["choices"][0]["finish_reason"] = "length"
    else:
        body["stop_reason"] = "max_tokens"
    cut = parse(api, body)
    assert (cut.state, cut.call_id, cut.doc_id) == ("incomplete", "", None)
```

::: details 看完整实现 · 哪个分支先于 single_read 返回
<<< @/../examples/model_lab/providers.py#parse [model_lab/providers.py · parse]

若要脱离配套工程复写上述函数，把 `import json`、`from dataclasses import dataclass`、前文的 `READ`、`Result`、`counts`、`single_read` 和 `parse` 放在同一文件。再补上[严格版 ReadArgs](./tools) 及其 Pydantic 导入，最后用 `parse("chat", action)` 核对最初的工具包。

在 `single_read` 调用处加断点，四次解析只有两次进入。`choice, = ...` 用拆包要求恰好一个候选。`calls` 暂存的是未验证的数据。只有终止原因符合本协议、数量和参数合法，才生成可执行的 `Result`。把有效调用的文档改为 8 时，会在 `single_read` 抛错，和长度截断是两个不同的故障。
:::

## 同题回放，专门制造失败

在 PyCharm 打开[配套工程](/workshop.zip)，右键运行 `try_providers.py`。默认使用 `httpx.MockTransport`。它拦截实际构造好的 HTTP 请求，按路径和问题选择合成回包。三种协议都跑同一组题，故意让计数不同。下列列名依次为题型、处理结果、Token 计数、工具参数。

```text
离线模拟 responses
text text (20, 4) None
tool tool (20, 4) 7
refusal refusal (20, 4) None
missing text None None
cut interrupted None None
```

Chat 和 Claude 题目的状态一致，前三行计数分别用 `(21, 4)` 和 `(22, 4)`。这是解析测试的数据，不能用来比较模型质量或费用。切换到 `model_lab/replay.py` 可以检查每一个回包。

| 要判断的情况 | Responses | Chat | Claude |
|---|---|---|---|
| 拒答标志 | 内容块 `refusal` | `message.refusal` | `stop_reason=refusal` |
| 等工具 | 完成并含 `function_call` | `finish_reason=tool_calls` | `stop_reason=tool_use` |
| 本实验文字流成功 | `response.completed` 携带最终文字 | `stop` 后收到 `[DONE]` | `end_turn` 后收到 `message_stop` |

`cut` 题已经送出“已收到”三个字，随后直接结束连接。仅看最后一个词，读者会以为完整。程序没有看到约定的终态，因而丢弃候选正文，调用方也不能把它缓存为成功答案。这个探针限于每个事件一行 `data:` 的合成文字流，完整 SSE、多候选、工具增量等要交给对应的 SDK 处理，详见[模型流式事件](./stream)。

::: details 进阶对照 · 从单行 data 检查文字流结束
<<< @/../examples/model_lab/providers.py#probe [model_lab/providers.py · text_probe]

先看 `stopped` 在哪里被设置，再找真正返回文字的那一行。这个探针检查文字流是否按协议结束。后面的 [SSE 客户端](./sse)处理应用自己定义的 `chunk / failed / done`，两层的事件名不能混用。
:::

## 可选的真实调用

先确认账号可用、模型支持相应端点及函数调用、费用与数据约定可接受。只在 `try_providers.py` 自己的 PyCharm 运行配置中设置下列一组变量，关闭共享配置。每次运行只发送一次查文档 7 的合成问题及工具说明，不上传文档正文，也不执行工具。

| `TUTORIAL_PROVIDER` | 需要另外配置 |
|---|---|
| `responses` 或 `chat` | `OPENAI_MODEL`、`OPENAI_API_KEY` |
| `anthropic` | `ANTHROPIC_MODEL`、`ANTHROPIC_API_KEY` |

未强制指定工具，得到 `text` 也是实际观测结果。若返回 400，先核对请求路径、工具层级和所选模型支持的输出上限参数。401 先确认密钥与服务匹配，日志仅记录协议名和错误分类。用完移除变量。其余故障情景固定在离线模式注入，不通过反复付费请求制造。

::: details 自测 · 第三方宣称兼容 Chat，为什么还要做这些题？
普通文字能通，只证明一种响应可读。工具参数可能丢失，流式输出也可能省略用量或提前终止。先记录逐项支持情况，在无法识别的终态上停止成功处理，再决定能否让特定业务使用它。
:::

## 自己动手

在 PyCharm 运行 `tests/test_model_lab.py` 中的 `test_wire_contract`。找出同一个测试如何在三种协议上运行。再构造一个 Chat 回包，让回复文字完整但调用因长度限制结束，预测还能否取到这段文字。

::: details 展开参考解法与验收结果
把下面的测试放在该测试文件内，沿用文件已经导入的 `packet` 和 `parse`。

```python
def test_length():
    body = packet("chat", "text")
    body["choices"][0]["finish_reason"] = "length"
    result = parse("chat", body)
    assert result.state == "incomplete"
    assert result.text == ""
```

原始消息仍有“已收到”。程序识别出终止原因，不允许把疑似截断的内容当成最终答案。
:::

**模型 API 与对话** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [OpenAI 工具调用](https://developers.openai.com/api/docs/guides/function-calling) · [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) · [Claude Messages](https://platform.claude.com/docs/en/api/messages/create) · [Claude 停止原因](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) · [Claude 流式事件](https://platform.claude.com/docs/en/build-with-claude/streaming)
