# 校验、转换与序列化

单个字段的范围检查可以放在 `Field` 上。标签要去重、公开文档必须有来源，这两条规则分别依赖一个字段和多个字段，需要不同的校验入口。

## 转换顺序决定拿到的类型

<<< @/../examples/engineering/e05_validation.py [engineering/e05_validation.py]

`field_validator` 默认在字段类型转换之后运行。此时可以对 `list[str]` 做清理。`dict.fromkeys` 按首次出现顺序去重。需要处理第三方原始格式时才选 `mode="before"`，此时拿到的可能是任何值。`model_validator(mode="after")` 收到已经完成字段解析的实例，跨字段校验成功时要返回 `self`。

## 如何把结果交给 HTTP 层

- `model_dump()` 得到 Python 字典，部分值仍可能是 datetime 等对象。
- `model_dump(mode="json")` 得到 JSON 兼容的 Python 数据，适合放进 HTTPX 的 `json=` 参数。
- `model_dump_json()` 得到 JSON 字符串，适合写入文本文件。再次序列化会多出一层引号。
- PATCH 更新时用 `exclude_unset=True` 只取客户端显式提交过的字段，能够区别“没传”和“传 null 清空”。

规则失败时在校验器中抛 `ValueError`，边界统一接收 `ValidationError`。不要在校验器里查数据库，避免仅仅构造一个对象就发生慢 I/O。

## 自己动手

分别构造 `Upload()`、`Upload(source=None)`，打印 `model_dump(exclude_unset=True)`。再构造一份公开文档但不给来源。

::: details 展开参考解法与验收结果
前两个值依次为 `{}` 和 `{'source': None}`。最后一个在模型级校验失败，错误路径通常为空元组，说明它不只针对某个字段。加上 `source="产品手册"` 后就能通过。
:::

延伸阅读 · [Pydantic 校验器](https://docs.pydantic.dev/latest/concepts/validators/)
