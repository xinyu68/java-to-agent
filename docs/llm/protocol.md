# 读懂一次模型请求与响应

服务端返回 HTTP 200，`output_text` 却是空字符串。是模型故障，还是程序没读对地方？排查这类问题要把 HTTP 状态、生成状态、输出项目和业务结论分开看。

## 两种接口从哪里读

| 位置 | Responses | Chat Completions |
|---|---|---|
| 请求入口 | `POST /v1/responses` | `POST /v1/chat/completions` |
| 主要输入 | `input` 可传文本或项目列表 | `messages` 消息列表 |
| 普通文本 | 遍历 `output` 中的消息内容 | 查看选中候选的 `message.content` |
| 函数请求 | `function_call` 项目 | `message.tool_calls` |
| 生成是否结束 | `status` 和不完整原因 | 每个候选的 `finish_reason` |
| 常见用量字段 | `input_tokens`、`output_tokens` | `prompt_tokens`、`completion_tokens` |

表中省略了流式形式和供应商扩展。Responses 的一次输出可能先有推理项目，再有函数请求或消息。Chat Completions 的 `finish_reason=tool_calls` 表示需要后续工具处理。

## 把简化的 Responses 回包分流

这段程序接收已经解码的字典。优先处理未完成和拒答，避免把候选文字当成最终结论。

<<< @/../examples/labs/l06_protocol.py [labs/l06_protocol.py]

```text
等待工具
支持分页
缺少文本
未完成
```

第一行说明本次推理完成，应用仍欠一次工具执行。第二行跳过了推理项目，读取消息里的正文。第四行哪怕有文字，也没有通过状态检查。真实系统中还要区分 `failed`、`cancelled`、进行中等状态，保存服务提供的错误分类。

## 收到合法工具和拒答，哪一步必须停下

先在上一段脚本的末尾追加这个合成回包。把 `call_id` 看成工具请求的流水号，`doc_id` 是要查询的业务主键。二者都合法，决定能否继续的还有同批次的其他内容。

```python
read = {"type": "function_call", "name": "read_document",
        "call_id": "c7", "arguments": '{"doc_id":7}'}
deny = {"type": "message", "content": [{"type": "refusal", "refusal": "拒绝"}]}
for status, items in [("completed", [read, deny]), ("completed", [deny, read]),
                      ("incomplete", [read]), ("completed", [read])]:
    print(classify({"status": status, "output": items}))
```

依次为拒答、拒答、未完成、等待工具。若把“遇到合法调用就返回”写在遍历中，第一组会提前放行。就像 Spring 拦截器在进入 Service 之前必须检查整个请求，此处要先确认终态，再扫描全部消息中的拒答，最后才细查工具。拒答与调用并存是人为构造的冲突情形，本服务选择停止。

::: details 从原始字典走到服务里的 SDK 对象
<<< @/../examples/qa/protocol.py#select [qa/protocol.py · 首轮守卫]

`classify` 用字典读字段，SDK 版 `select_call` 用属性。后者接收本次用户选中的文档号，只有通过检查才会返回调用对象。`ReadArgs` 是[工具参数](./tools)中的严格整数模型。拒答抛出的 `ValueError` 由本教程的问答接口映射为普通请求 502、已开流请求 `failed`，没有查询、回填或第二轮模型调用。应用可以另设拒答提示，需同步更新调用方约定。
:::

::: details 服务回归 · 如何证明一次库都没读
在 PyCharm 运行 `tests/test_qa.py` 的 `test_mixed_refusal_stops_before_read`。`connect` 使用临时数据库和本地传输，`write` 先写入一篇允许读取的文档。测试故意让读取函数一被调用就失败，防止“读了但没返回给用户”逃过断言。

<<< @/../examples/tests/test_qa.py#mixed [tests/test_qa.py]

每个接口只发一轮，所以两个接口累计两次。将插入位置从 0 改到 1，结果应保持一致。
:::

## 按一条请求定位丢失的内容

假设用户看到了空白页面。先在接入层查 HTTP 状态和自己的请求编号，再在模型客户端记录返回对象的 `id`、`status`、输出类型列表和可取得的 `usage`。最后看前端是否收到业务完成事件。响应对象 ID、HTTP 追踪头和本地请求编号作用不同，排查时让它们能相互关联。

Java 中可以把输出类型映射为多个 DTO，按类型字段分派。若把所有应答压成单个 `String`，工具请求、拒答和空结果会在最需要区别的时候丢失信息。

::: details 自测 · 可以直接记录完整请求和原始响应来方便排错吗？
默认只记录必要的元数据。原文、对话和工具参数可能包含敏感数据。用合成样本复现解析错误，必要时走受控的脱敏流程。
:::

::: details 面试追问 · 日志里的三个编号各用在哪里？
本地 request_id 串起一次用户提问，模型响应 ID 区分两轮生成，call_id 关联某个工具请求与其结果。一个用户请求可以对应多个模型响应。
:::

## 同一条业务结果，三个协议怎样关联

假设上游让你读取 7 号文档。下面仅展示回填的关键字段，实际调用还要带前一轮的原始输出。把关联字段视作数据库外键，按协议逐项核对。

| 协议 | 从哪取编号 | 如何把正文交回去 |
|---|---|---|
| Responses | `function_call.call_id` | `function_call_output.call_id` 和字符串 `output` |
| Chat Completions | `message.tool_calls[i].id` | `role=tool` 消息的 `tool_call_id` 和 `content` |
| Anthropic Messages | `tool_use.id` | 下一条用户消息中的 `tool_result.tool_use_id` |

例如 Responses 的调用同时有 `id=fc_9` 和 `call_id=call_7`，后续使用 `call_7`。只保存一段最终文本会丢失这个关系。保留原生项目以便构建下一轮，业务层再读取统一结果。

::: details 自测 · 兼容接口接受 HTTP 请求，能宣布迁移成功吗？
还要对比主动调用、主动拒绝、只回文本、用量缺失和中途断流。先记录原生终止状态和项目类型，再看业务层是否走到了同一分支。[三协议实验](./adapters)给出可重复的回包。只改地址无法验证这些行为。
:::

## 自己动手

在 PyCharm 中运行 `labs/l06_protocol.py`。构造一个只有拒答项目的消息，再让它和工具请求同时出现。本例按什么顺序处理？

::: details 展开参考解法与验收结果
```python
refusal = {"type": "message", "content": [{"type": "refusal", "refusal": "无法回答"}]}
print(classify({"status": "completed", "output": [call, refusal]}))
```
输出“拒答”。这是本应用选择的保守策略，同一批输出中出现拒答时停止工具执行。
:::

**模型 API 与对话** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [文本生成](https://developers.openai.com/api/docs/guides/text) · [函数调用](https://developers.openai.com/api/docs/guides/function-calling) · [结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs) · [DeepSeek 首次调用](https://api-docs.deepseek.com/)
