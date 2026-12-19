# 校验、转换与序列化

单个字段的范围检查可以放在 `Field` 上。标签要去重、公开文档必须有来源，这两条规则分别依赖一个字段和多个字段，需要不同的校验入口。

## 转换顺序决定拿到的类型

<<< @/../examples/engineering/e05_validation.py [engineering/e05_validation.py]

```text
{'tags': ['AI', 'Java']}
{"tags":["AI","Java"],"public":false,"source":null}
```

输入的四项先变成 `["AI", "AI", "Java"]`，空白项被过滤。再按首次出现顺序保留两个标签。最后 `public` 采用默认值 `False`，所以缺少来源也能通过。第一行只导出显式提交的字段，第二行连同默认值一起转成 JSON。

`field_validator` 默认在字段类型转换之后运行。此时可以对 `list[str]` 做清理。`dict.fromkeys` 按首次出现顺序去重。需要处理第三方原始格式时才选 `mode="before"`，此时拿到的可能是任何值。`model_validator(mode="after")` 收到已经完成字段解析的实例，跨字段校验成功时要返回 `self`。

## 如何把结果交给 HTTP 层

- `model_dump()` 得到 Python 字典，部分值仍可能是 datetime 等对象。
- `model_dump(mode="json")` 得到 JSON 兼容的 Python 数据，适合放进 HTTPX 的 `json=` 参数。
- `model_dump_json()` 得到 JSON 字符串，适合写入文本文件。再次序列化会多出一层引号。
- PATCH 更新时用 `exclude_unset=True` 只取客户端显式提交过的字段，能够区别“没传”和“传 null 清空”。

规则失败时在校验器中抛 `ValueError`，边界统一接收 `ValidationError`。不要在校验器里查数据库，避免仅仅构造一个对象就发生慢 I/O。

假设数据库里已有 `public=True` 和合法来源。客户端只想换标签，若把第二行所有字段都覆盖回去，就会把公开文档改成私有并清空来源。更新时先取提交的差异，合并旧数据后再校验整份文档，才能检查跨字段约束。

## 一次局部更新如何绕过校验

假设文档已经公开，编辑页只提交了一项 `{"source": null}`。单独检查这份补丁会通过，缺省的 `public` 是 `False`。合并后却变成了“公开且没有来源”。在当前文件末尾依次跑下面三步。

```python
from pydantic import ValidationError

old = Upload(public=True, source="手册")
patch = Upload(source=None).model_dump(exclude_unset=True)
print(patch)
print(old.model_copy(update=patch).source)

try:
    Upload.model_validate(old.model_dump() | patch)
except ValidationError as exc:
    first = exc.errors()[0]
    print(first["loc"], first["type"])
```

```text
{'source': None}
None
() value_error
```

`model_copy(update=...)` 信任更新值，不重新执行校验器。字典合并时右侧字段优先，`model_validate` 收到合并后的完整字典，才有机会执行跨字段检查。错误位置是空元组，说明失败对象是整个模型。把 `Upload(source=None)` 换成 `Upload()`，补丁就是空字典，原来源被保留。

### 校验器该放在哪里

- 兼容历史输入 `"AI,Java"` 时可以在 `@field_validator("tags", mode="before")` 里只对字符串做 `split(",")`，其他原值交给类型系统。先确认协议真的允许这种写法。
- 当前 `unique_tags` 用默认的 after 模式，接收已经通过元素校验的列表。若直接传入字符串且没有 before 处理，它没有机会修复输入。
- 验证通过后，给 HTTP 客户端的 `json=` 传 `model_dump(mode="json")` 生成的字典。若传 `model_dump_json()` 返回的字符串，客户端会把整段 JSON 再编码成一个字符串。

::: details 试一试 · 把补丁的 exclude_unset 换成 exclude_none 会怎样？
显式清空来源的意图丢失，同时默认的 `public=False` 和空标签会进入补丁，可能意外取消公开并清空标签。更新请求必须能区分“没提交”和“提交空值”。
:::

::: details 自测 · 显式传 public=False，它和默认值相同，exclude_unset 会删掉它吗？
会保留。`Upload(public=False).model_dump(exclude_unset=True)` 得到 `{"public": False}`。这个选项看字段有没有传过。`exclude_defaults=True` 才按是否等于默认值过滤。
:::

## 自己动手

在 PyCharm 调试 `e05_validation.py`，分别在两个校验器打断点。第一次看 `items`，第二次看 `self.tags`，比较清理前后的值。

分别构造 `Upload()`、`Upload(source=None)`，打印 `model_dump(exclude_unset=True)`。再构造一份公开文档但不给来源。

::: details 展开参考解法与验收结果
前两个值依次为 `{}` 和 `{'source': None}`。最后一个在模型级校验失败，错误路径通常为空元组，说明它不只针对某个字段。加上 `source="产品手册"` 后就能通过。
:::

延伸阅读 · [Pydantic 校验器](https://docs.pydantic.dev/latest/concepts/validators/)
