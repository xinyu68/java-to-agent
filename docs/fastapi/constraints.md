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

## 自己动手

运行 `f05_constraints.py`，把错误分支的 `detail[0]` 改成遍历全部 `detail`。一起传空白关键词和字符串形式的 `limit`，检查能否定位两个问题。

给合法请求额外加一个 `limt` 字段，模拟前端拼错。随后去掉 `extra="forbid"` 再试。

::: details 展开参考解法与验收结果
第一次会得到 `extra_forbidden`。去掉额外字段限制后，模型默认忽略未知字段。如果只传 `limt`，实际返回的是 `limit` 的默认值 10。与调用方约定严格契约的接口建议保留这个限制。
:::

延伸阅读 · [请求体中的 Field](https://fastapi.tiangolo.com/zh/tutorial/body-fields/)
