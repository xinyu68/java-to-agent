# 结构化输出与 JSON Schema

产品要一个“查到依据”标记和一句原文。第一版让模型输出“是，见接口规范”，后端再按逗号切分。模型换成换行、加一句解释或改用英文逗号时，解析就变得很脆弱。

## 从接口契约开始

- 自由文本适合直接给人阅读，难以稳定地映射成 DTO。
- JSON 模式约束 JSON 语法。字段名称或类型仍可能变化，也要处理响应不完整的情况。
- 结构化输出在受支持的模型与 Schema 范围内，约束正常完成的生成结果。拒答、生成中止和业务事实错误仍要另查。

我们约定 `found` 为布尔值，`quote` 为字符串或空值。即便没有证据也要返回 `quote` 这个键，值写 `null`。下面观察 Pydantic 生成的规则，并验证一个缺字段的样本。

## 必须出现的字段也可以为空

<<< @/../examples/labs/l09_schema.py [labs/l09_schema.py]

```text
['found', 'quote'] False
found=False quote=None
missing
```

`required` 要求两个键都存在。`str | None` 表示值允许为空，增加 `= None` 才会让本地解析在缺失时补默认值。`additionalProperties: false` 限制额外属性。严格模式下，字符串 `"false"` 也不会自动变成布尔值。

## 把结构交给 SDK

以下是**接入片段**，沿用上面的 Finding 类，`client` 为同步 OpenAI 客户端，`model` 为已确认支持结构化输出的模型。它展示真实调用位置，不属于上方离线脚本。

```python
def extract(client, model, body):
    response = client.responses.parse(
        model=model, store=False,
        instructions="提取明确写出分页能力的一句原文。缺少依据时 found 为假，quote 为空。",
        input=body, text_format=Finding,
    )
    if response.status != "completed" or response.output_parsed is None:
        raise ValueError("未得到完整结构")
    return response.output_parsed
```

`responses.parse` 把模型类转换成接口需要的格式，再尝试把输出解析回对象。若直接构造 Responses 请求，结构约束位于 `text.format`。不要照搬另一接口的 `response_format` 参数。若收到 400，核对模型的支持范围、对象层级是否关闭额外字段，以及各属性是否按接口要求列为必填。不要假定完整 JSON Schema 规范中的特性都被支持。

下载工程后可以在 `tests/test_qa.py` 的 `test_sdk_parse` 查看 SDK 如何用固定响应完成一次解析。生产代码要在调用处处理解析抛出的异常，并在无结果时区分拒答和截断。

::: details 自测 · 当 found 为真、quote 为 null 时，当前模型会报错吗？
不会。两个字段各自符合类型。它们之间的关系需要下一章的业务校验。
:::

::: details 面试追问 · 接口升级时怎样兼容旧的结构结果？
给已保存的结果关联 Schema 版本，按旧模型读入再显式转换。新字段允许未知时记录为空，无法确定的事实不应靠默认值补齐。保留旧样本做回归。
:::

## 三条返回路径必须分开建模

Java 里的 `Optional<String>` 只能表达有值或无值。若一个接口把下面三种响应全转成 `quote = null`，调用方无法决定应该提示用户、重试，还是展示缺乏依据。

| 原生响应 | 应用判断 | 后续处理 |
|---|---|---|
| 已完成，模型给出 `found=false, quote=null` | 业务无证据 | 显示“资料没有说明” |
| 消息里有 `refusal` 内容块 | 模型拒答 | 不解析为业务对象，按产品规则提示 |
| `status=incomplete`，原因是输出预算不足 | 结果不完整 | 不拼接 JSON，检查上限和输入规模 |

在 Responses 原始 JSON 中先检查状态，再遍历消息内容。下面的函数只判断能否进入结构解析。SDK 对象改用属性读取，最终结果仍须做类型和语义校验。

```python
def classify(reply):
    if reply.get("status") != "completed":
        return "unfinished"
    parts = [part for item in reply.get("output", []) if item["type"] == "message"
             for part in item.get("content", [])]
    if any(p["type"] == "refusal" for p in parts):
        return "refused"
    return "parse" if any(p["type"] == "output_text" for p in parts) else "no_text"
```

**兼容性练习。** 把一个选填字段改成必填但可为 null，打印两版 `model_json_schema()` 中的 required 数组。严格模式要求对象明确关闭额外字段，嵌套对象也要检查。供应商可能只支持 JSON Schema 子集。用一个最小请求单独验证功能，遇到不支持的约束，保留应用侧校验并显式记录差异。

## 自己动手

在 PyCharm 中运行 `labs/l09_schema.py`。增加 `source_id: int | None`，依次输入缺字段、字符串编号和整数编号。

::: details 展开参考解法与验收结果
缺字段产生 `missing`，字符串编号在当前严格模式下产生 `int_type`。输入 `{"found":true,"quote":"支持分页。","source_id":7}` 才能通过。编号是否属于当前用户，还得回数据库检查。
:::

**结构化输出与工具调用** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs) · [Pydantic 严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/) · [OpenAI Python SDK](https://github.com/openai/openai-python)
