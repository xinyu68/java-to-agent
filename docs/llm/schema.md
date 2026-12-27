# 结构化输出与 JSON Schema

产品要一个“查到依据”标记和一句原文。第一版让模型输出“是，见接口规范”，后端再按逗号切分。模型换成换行、加一句解释或改用英文逗号时，解析就变得很脆弱。

## 从接口契约开始

- 自由文本适合直接给人阅读，难以稳定地映射成 DTO。
- JSON 模式约束 JSON 语法。字段名称或类型仍可能变化，也要处理响应不完整的情况。
- 结构化输出在受支持的模型与 Schema 范围内，约束正常完成的生成结果。拒答、生成中止和业务事实错误仍要另查。

我们约定 `found` 为布尔值，`quote` 为字符串或空值。即便没有证据也要返回 `quote` 这个键，值写 `null`。下面观察 Pydantic 生成的规则，并验证一个缺字段的样本。

## 必须出现的字段也可以为空

<<< @/../examples/labs/l09_schema.py#basic [labs/l09_schema.py]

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
    if response.status != "completed":
        raise ValueError("未完成")
    if any(p.type == "refusal" for m in response.output
           if m.type == "message" for p in m.content):
        raise ValueError("拒答")
    if response.output_parsed is None:
        raise ValueError("未得到完整结构")
    return response.output_parsed
```

`responses.parse` 把模型类转换成接口需要的格式，再尝试把输出解析回对象。若直接构造 Responses 请求，结构约束位于 `text.format`。不要照搬另一接口的 `response_format` 参数。若收到 400，核对模型的支持范围、对象层级是否关闭额外字段，以及各属性是否按接口要求列为必填。不要假定完整 JSON Schema 规范中的特性都被支持。

`tests/test_qa.py` 中的 `test_sdk_parse` 使用固定响应验证 SDK 解析。生产代码要在调用处处理解析抛出的异常，并在无结果时区分拒答和截断。

::: details 当 found 为真、quote 为 null 时，当前模型会报错吗？
不会。两个字段各自符合类型。它们之间的关系需要下一章的业务校验。
:::

::: details 接口升级时怎样兼容旧的结构结果？
给已保存的结果关联 Schema 版本，按旧模型读入再显式转换。新字段允许未知时记录为空，无法确定的事实不应靠默认值补齐。保留旧样本做回归。
:::

## 三条返回路径必须分开建模

Java 里的 `Optional<String>` 只能表达有值或无值。若一个接口把下面三种响应全转成 `quote = null`，调用方无法决定应该提示用户、重试，还是展示缺乏依据。

| 原生响应 | 应用判断 | 后续处理 |
|---|---|---|
| 已完成，模型给出 `found=false, quote=null` | 业务无证据 | 显示“资料没有说明” |
| 消息里有 `refusal` 内容块 | 模型拒答 | 不解析为业务对象，按产品规则提示 |
| `status=incomplete`，原因是输出预算不足 | 结果不完整 | 不拼接 JSON，检查上限和输入规模 |

下面的完整文件先演示字段校验，再用 `decode` 区分三种状态。只有完成且未拒答，才能把唯一一个 JSON 文本块交给 `Finding.model_validate_json`。

<<< @/../examples/labs/l09_schema.py [labs/l09_schema.py · 完整文件]

```text
['found', 'quote'] False
found=False quote=None
missing
('无依据', Finding(found=False, quote=None))
('未完成', None)
('拒答', None)
```

最后三行响应都有同一段合法 JSON，只有第四行的“无依据”创建了业务对象。第五行在检查 `status` 时返回。第六行多了拒答内容块，即使有文字也停止。

如果第一份完成的 JSON 只有 `{"quote":null}`，则缺少 `found`。`ValidationError` 的位置是 `('found',)`，类型是 `missing`。`false` 才是明确的业务值，缺键说明服务没有履行契约。

回到 SDK 版，`responses.parse` 可能在返回之前已经做了解析。上面调用后的判断只能阻止把失败当作业务成功。必须在构造任何业务对象之前就分流时，取原始响应按上述顺序检查。工程中的 `test_sdk_parse` 使用同一个 `Finding` 验证正常输入和缺字段，过程无网络请求。

## 多一个来源编号，旧调用会怎样

假设给 `Finding` 增加 `source_id: int | None`。在 Pydantic 中，这会把 `source_id` 加入 `required`。如果写成 `source_id: int | None = None`，本地解析器允许省略它。

| 使用前一种声明时 | 结果 |
|---|---|
| 旧消息省略 `source_id` | `missing` |
| `"source_id":"7"` | 严格整数校验报 `int_type` |
| `"source_id":7` | 类型通过，服务继续核对文档可见性 |
| `{"found":false,"quote":null,"source_id":null}` | 三个键都在，允许无依据 |

服务端严格模式与本地默认值是两套约束。嵌套对象也需要检查额外字段规则。若供应商只支持部分 Schema，应用侧仍要保留自己的业务校验。

**结构化输出与工具调用** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs) · [Pydantic 严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/) · [OpenAI Python SDK](https://github.com/openai/openai-python)
