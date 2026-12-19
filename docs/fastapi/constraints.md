# 参数校验与 422 排查

请求里有 `query`，为什么还会收到 422？从三个输入复现问题。第一个缺少字段，第二个只有空白，第三个把条数发成了字符串。

## 从错误定位到责任字段

<<< @/../examples/web/f05_constraints.py [web/f05_constraints.py]

```text
['body', 'query'] missing
['body', 'query'] string_too_short
['body', 'limit'] int_type
200 {'query': 'a', 'limit': 5}
```

读第一行时，把 `body` 当成“到请求体里找”，`query` 当成“字段名叫 query”。它和 URL 的查询参数恰好同名。第三行的 `int_type` 说明字段找到了，但值的类型不符合约定。

`str_strip_whitespace=True` 会先清理字符串，因此用 `min_length=1` 才能同时拒绝空串和全空格。`strict=True` 拒绝隐式地将字符串数字转为整数，适合要求上游遵守固定 JSON 类型的场景。查询串在网络上本就是文本，将这种严格设置生搬到查询参数上会引发新的问题。

| 请求体 | 预计状态 | 第一个错误类型 |
|---|---|---|
| `{}` | 422 | `missing` |
| `{"query":" "}` | 422 | `string_too_short` |
| `{"query":"a","limit":"5"}` | 422 | `int_type` |
| `{"query":"a","limit":5}` | 200 | 无 |

## 在断点里确认校验发生的位置

在 `return payload` 那行打断点。前三个请求都停不到这里，因为框架在调用业务函数前已经完成模型解析。Java 里常把约束写在 DTO 上，FastAPI 在绑定请求体时也会触发校验。资源不存在、权限不足和版本冲突应由业务层分别处理，不能全塞进字段校验。

如果 `detail` 里出现多个错误，逐项检查 `loc`。列表里的路径可能像 `["body","items",1,"title"]`，这里的 1 指第二个元素。日志里只保留必要的路径和类型，避免把用户整段文本写进去。

::: details 自测 · 只传 {"query":" a "}，缺少 limit 会报 missing 吗？
会返回 200，响应为 `{"query":"a","limit":10}`。输入两端的空格被清理，`limit` 有默认值。若改为显式提交 `"limit": null`，严格整数字段就会拒绝它。
:::

## 嵌套校验失败时，精确定位到第几个标签

在 `web/f04_contract.py` 中，`Search.where` 必填。里面的 `Filter.tags` 可以省略，`default_factory=list` 给每次构建生成新列表。约束写在列表元素上才会逐个检查。

```python
class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tags: list[Annotated[str, Field(min_length=1)]] = Field(default_factory=list)
```

试着请求 `?limit=0`，同时发送以下对象。先猜出两处错误再看第二行输出。

```json
{"query":"接口","where":{"tags":["后端",""]}}
```

```text
[['body', 'where', 'tags', 1], ['query', 'limit']]
```

测试提取每个错误的 `loc` 后排序，避免依赖错误报告顺序。数组从零开始计数，1 指向空字符串。只把 `limit` 调大仍会返回 422。两个模型分别禁止额外字段，内层拼成 `tag` 时也能发现，外层配置不会自动传给独立定义的子模型。

::: details 把 tags 改成空数组或只含一个空格，能通过吗？
这两个输入都能通过当前类型检查。列表长度和元素长度是两层约束。若要求至少一个非空白标签，从 pydantic 导入 `StringConstraints`，定义 `Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]`，再用 `tags: list[Tag] = Field(min_length=1)`，去掉默认值使其必填。分别测试缺字段、空数组、空格和正常值。
:::

## 自己动手

运行 `f05_constraints.py`，把错误分支的 `detail[0]` 改成遍历全部 `detail`。一起传空白关键词和字符串形式的 `limit`，检查能否定位两个问题。

给合法请求额外加一个 `limt` 字段，模拟前端拼错。随后去掉 `extra="forbid"` 再试。

::: details 展开参考解法与验收结果
第一次会得到 `extra_forbidden`。去掉额外字段限制后，模型默认忽略未知字段。如果只传 `limt`，实际返回的是 `limit` 的默认值 10。与调用方约定严格契约的接口建议保留这个限制。
:::

延伸阅读 · [请求体中的 Field](https://fastapi.tiangolo.com/zh/tutorial/body-fields/)
