# 执行工具与回填结果

模型已经给出 `read_document(7)`。下一次模型调用必须知道它刚才请求了什么、程序执行得到什么。我们先手动串起这一轮，再和 SDK 的真实调用位置对照。

## 追踪一个调用编号

下方固定了模型第一次的返回，模拟数据库里还有另一位用户的文档 8。读到 `lookup` 前先预测 Alice 能看到什么。

<<< @/../examples/labs/l12_loop.py [labs/l12_loop.py]

```text
3 call_7
{"body": "支持分页。"}
```

第一项是用户的问题，第二项是模型提出的动作，第三项才是程序读取的事实。`extend` 将项目逐个并入输入，`append` 添加一个新的工具结果。误用 `append(first)` 会多套一层列表。直接回填“查询成功”也不够，模型仍然看不到正文。

## 放回实际的 Responses 调用

下面是综合项目的核心调用顺序。为看清输入输出，省略了客户端创建与错误分支。这里的 `first` 是响应对象，`items` 从最初的输入重新开始。

```python
first = await client.responses.create(
    **common, input=items, include=["reasoning.encrypted_content"],
    tool_choice={"type": "function", "name": "read_document"},
    parallel_tool_calls=False,
)
call = select_call(first, question.doc_id)
body = await lookup(question.doc_id)
items.extend(first.output)
items.append(feedback(call, body))
stream = await client.responses.create(
    **common, input=items, tool_choice="none", stream=True,
)
```

`common` 每轮都含模型、指令、工具定义和 `store=False`。本例手动传回完整输出列表。对于需要保留推理项的模型，按接口要求携带相应的加密内容，保留原项，不要自己构造或展示内部推理。第二轮禁用工具，最多查一次，再生成结果。

## 如果卡在第二次请求

先检查工具结果的 `call_id` 是否一一对应，再查是否遗漏首轮输出项。若调用日志里只有第一次请求，可能是本地参数校验未通过。若查库超时，停止并返回“当前无法确认”，不要伪造一份空文档让模型继续回答。

::: details 自测 · 为什么不能把查询返回的正文再当作一条用户问题发送？
这样会丢失工具请求与结果的对应关系，也可能让模型误解材料的来源。使用对应协议的回填类型，并继续把内容视作不可信数据。
:::

::: details 面试追问 · 如果在工具执行后、返回模型前进程重启怎么办？
先说清当前示例没有持久化。只读能力可在重新鉴权后重查。将来若有写操作，需要保存任务和动作的执行状态，使用业务幂等键核验结果，不能只靠模型生成的调用编号去重。
:::

## 并行读两篇，先完成的结果属于谁

这是扩展练习。原服务继续限制一次读取。假设两份文档都已授权，模型先请求 `a → 7`，再请求 `b → 8`。第 8 篇更短，先完成。若拿完成顺序去和请求顺序做 zip，两份正文就会交换。

<<< @/../examples/try_llm_limits.py#parallel [try_llm_limits.py · 批量回填]

运行 `try_llm_limits.py`。异步读 7 时让出一次执行权，读 8 先结束。屏幕上先是完成顺序，后面是实际回填的关联关系。

```text
[8, 7] [('a', '支持分页'), ('b', '上限五十条')]
```

`TaskGroup` 退出前会等待组内任务。若一项抛出普通异常，组内其他任务会被取消并等待收尾，失败以异常组传播。这里选择整批失败，调用方要处理异常，不能假设已发给外部的操作也能撤销。原始工具参数仍应先通过严格模型校验，读库时再按身份过滤。

::: details 在 PyCharm 加一个断点 · 把 allowed 改成 {7}
第一道权限检查抛出 PermissionError，两个读取函数均不进入。再将调用 ID 改成相同值，应该先得到 ValueError。运行 `tests/test_llm_limits.py` 中的 test_feedback 检查这两条路径。
:::

## 自己动手

在 PyCharm 中运行 `labs/l12_loop.py`。先把选中的编号改为 8，保持模型参数为 7。再把参数也改为 8，身份始终为 Alice。

::: details 展开参考解法与验收结果
第一次在编号检查处抛出 ValueError，数据库不会被访问。第二次编号一致，但 Alice 看不到 Bob 的文档，抛出 LookupError。区分这两个拒绝点才能准确定位权限问题。
:::

**结构化输出与工具调用** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [函数调用](https://developers.openai.com/api/docs/guides/function-calling) · [推理与用量](https://developers.openai.com/api/docs/guides/reasoning) · [会话状态](https://developers.openai.com/api/docs/guides/conversation-state)
